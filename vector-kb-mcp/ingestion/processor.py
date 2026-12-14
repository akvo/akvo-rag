import asyncio
import hashlib
import logging
import os
from typing import Any, Dict, List, Optional
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from core.exceptions import DocumentProcessingError, SecurityValidationError
from models.document import Document
from models.document_chunk import DocumentChunk
from models.processing_task import ProcessingTask
from parser import parse_file_bytes
from chunker import TextChunker, DocumentChunkDTO
from storage.minio_storage import (
    MinioStorageService,
    storage_service as default_storage,
)
from db.session import get_db_session
from retriever.chroma_retriever import ChromaRetriever

logger = logging.getLogger("vector-kb-mcp.ingestion.processor")


class IngestionProcessor:
    """
    Unified, DRY document ingestion pipeline processor.
    Handles streaming MinIO download, text parsing, deterministic chunking,
    batch embedding generation, ChromaDB vector upsertion, and atomic
    PostgreSQL 17 state management with decoupled connection lifecycles.
    """

    def __init__(
        self,
        minio_client: Optional[Any] = None,
        openai_client: Optional[AsyncOpenAI] = None,
        chroma_client: Optional[Any] = None,
        retriever: Optional[ChromaRetriever] = None,
        storage_service: Optional[MinioStorageService] = None,
        embedding_model: str = "text-embedding-3-small",
        expected_dim: int = 1536,
        batch_size: int = 50,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
    ):
        self.storage = storage_service or default_storage
        if minio_client is not None:
            self.storage = MinioStorageService(client_override=minio_client)

        self.openai = openai_client
        self.chroma = chroma_client
        self.embedding_model = embedding_model
        self.expected_dim = expected_dim
        self.batch_size = batch_size
        self.chunker = TextChunker(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )

        if retriever is not None:
            self.retriever = retriever
        elif chroma_client is not None and openai_client is not None:
            self.retriever = ChromaRetriever(
                chroma_client=chroma_client,
                openai_client=openai_client,
                embedding_model=embedding_model,
                expected_dim=expected_dim,
            )
        else:
            self.retriever = None

    async def process_document(
        self,
        task_payload: Dict[str, Any],
        db: Optional[AsyncSession] = None,
    ) -> Dict[str, Any]:
        """
        Execute end-to-end ingestion on a task payload with strict database
        connection release during external network and embedding I/O.
        """
        doc_id_raw = (
            task_payload.get("document_id")
            or task_payload.get("doc_id")
            or task_payload.get("id")
        )
        upload_id = task_payload.get("upload_id") or task_payload.get(
            "task_id"
        )
        kb_id_raw = task_payload.get("kb_id")
        bucket = task_payload.get("minio_bucket", "documents")
        key = task_payload.get("minio_key") or task_payload.get(
            "file_path", ""
        )
        filename = task_payload.get("filename") or task_payload.get(
            "file_name", ""
        )
        content_type = task_payload.get(
            "content_type", "application/octet-stream"
        )
        file_size = task_payload.get("file_size", 0)

        # -------------------------------------------------------------
        # Phase 1: Resolve / Create Document Record & Set PROCESSING
        # -------------------------------------------------------------
        doc_id: int = 0
        task_id: Any = None
        kb_id: int = 0

        async def _step_init_db(session: AsyncSession):
            nonlocal doc_id, task_id, kb_id, filename, key
            doc = await self._resolve_document(
                db=session,
                doc_id_raw=doc_id_raw,
                upload_id=upload_id,
                kb_id_raw=kb_id_raw,
                filename=filename,
                key=key,
                file_size=file_size,
                content_type=content_type,
            )
            if not doc:
                raise DocumentProcessingError(
                    "Document could not be found or created."
                )

            kb_id = doc.knowledge_base_id
            filename = doc.file_name
            key = doc.file_path
            doc_id = doc.id

            # Security Check: Cross-Tenant Key Prefix Isolation
            expected_prefix = f"kb_{kb_id}/"
            if not key.startswith(expected_prefix):
                raise SecurityValidationError(
                    f"Invalid S3 key prefix '{key}' for KB #{kb_id}. "
                    f"Expected prefix '{expected_prefix}'"
                )

            task = await self._resolve_task(
                db=session,
                doc=doc,
                upload_id=upload_id,
                task_id_raw=str(
                    task_payload.get("task_id") or doc_id_raw or doc.id
                ),
            )
            task_id = task.id or task.task_id

            doc.status = "PROCESSING"
            task.status = "PROCESSING"
            await session.commit()
            return doc, task

        if db is not None:
            await _step_init_db(db)
        else:
            async with get_db_session() as init_session:
                await _step_init_db(init_session)

        # -------------------------------------------------------------
        # Phase 2: External Network & CPU I/O (ZERO DB connection held)
        # -------------------------------------------------------------
        try:
            # 1. Stream Download File from MinIO
            raw_bytes = await asyncio.to_thread(
                self.storage.download_file_bytes, key, bucket
            )
            if not raw_bytes:
                raise DocumentProcessingError(
                    f"Downloaded zero bytes from MinIO for key '{key}'"
                )

            # Security Check: File Size Ceiling (50MB)
            max_file_size = 50 * 1024 * 1024
            if len(raw_bytes) > max_file_size:
                raise DocumentProcessingError(
                    f"File '{filename}' exceeds maximum allowed size of 50MB"
                )

            file_hash = hashlib.sha256(raw_bytes).hexdigest()
            actual_file_size = len(raw_bytes)

            # 2. Extract Text via Appropriate Parser
            parsed_doc = await self._parse_file_bytes(raw_bytes, filename)

            # Check if any extractable text was found
            has_text = any(p.text and p.text.strip() for p in parsed_doc.pages)
            if not has_text:
                raise DocumentProcessingError(
                    f"No extractable text found in '{filename}'"
                )

            # Security Check: Extracted Text Ceiling (50MB)
            total_text_len = sum(len(p.text) for p in parsed_doc.pages)
            if total_text_len > max_file_size:
                raise DocumentProcessingError(
                    f"Extracted text from '{filename}' exceeds 50MB safety ceiling"  # noqa
                )

            # 3. Split Text into Deterministic Chunks
            chunks: List[DocumentChunkDTO] = self.chunker.chunk_document(
                parsed_doc, kb_id=kb_id
            )
            if not chunks:
                raise DocumentProcessingError(
                    f"No text chunks generated for '{filename}'"
                )

            # 4. Generate Batch Embeddings & Upsert to ChromaDB
            await self._embed_and_upsert_chunks(
                kb_id=kb_id,
                doc_id=doc_id,
                chunks=chunks,
                filename=filename,
            )

            # -------------------------------------------------------------
            # Phase 3: Atomically Persist Chunks and Update Status in DB
            # -------------------------------------------------------------
            async def _step_persist_db(session: AsyncSession):
                # Reload document record in clean transaction
                doc_stmt = select(Document).where(Document.id == doc_id)
                doc_res = await session.execute(doc_stmt)
                doc_record = doc_res.scalar_one_or_none()

                if doc_record:
                    doc_record.file_hash = file_hash
                    doc_record.file_size = actual_file_size
                    doc_record.status = "INDEXED"
                    current_meta = doc_record.metadata_ or {}
                    current_meta["chunk_count"] = len(chunks)
                    current_meta["total_pages"] = parsed_doc.total_pages
                    doc_record.metadata_ = current_meta

                # Update processing task
                if isinstance(task_id, int):
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.id == task_id
                    )
                else:
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.task_id == str(task_id)
                    )
                task_res = await session.execute(task_stmt)
                task_record = task_res.scalar_one_or_none()
                if task_record:
                    task_record.status = "COMPLETED"
                    task_record.error_message = None

                # Upsert chunks deterministically using database
                # on_conflict_do_update
                chunk_ids = [c.chunk_id for c in chunks]
                chunk_values = [
                    {
                        "id": c.chunk_id,
                        "kb_id": kb_id,
                        "document_id": doc_id,
                        "chunk_index": c.chunk_index,
                        "file_name": filename,
                        "chunk_metadata": {
                            **c.metadata,
                            "document_id": doc_id,
                        },
                        "content_hash": c.content_hash,
                    }
                    for c in chunks
                ]

                dialect_name = ""
                try:
                    bind = session.get_bind()
                    if bind and hasattr(bind, "dialect"):
                        dialect_name = bind.dialect.name
                except Exception:
                    pass

                if chunk_values:
                    if dialect_name == "postgresql":
                        from sqlalchemy.dialects.postgresql import (
                            insert as pg_insert,
                        )

                        stmt = pg_insert(DocumentChunk).values(chunk_values)
                        stmt = stmt.on_conflict_do_update(
                            index_elements=[DocumentChunk.id],
                            set_={
                                "kb_id": stmt.excluded.kb_id,
                                "document_id": stmt.excluded.document_id,
                                "chunk_index": stmt.excluded.chunk_index,
                                "file_name": stmt.excluded.file_name,
                                "chunk_metadata": stmt.excluded.chunk_metadata,
                                "content_hash": stmt.excluded.content_hash,
                            },
                        )
                        await session.execute(stmt)
                    elif dialect_name == "sqlite":
                        from sqlalchemy.dialects.sqlite import (
                            insert as sqlite_insert,
                        )

                        stmt = sqlite_insert(DocumentChunk).values(
                            chunk_values
                        )
                        stmt = stmt.on_conflict_do_update(
                            index_elements=[DocumentChunk.id],
                            set_={
                                "kb_id": stmt.excluded.kb_id,
                                "document_id": stmt.excluded.document_id,
                                "chunk_index": stmt.excluded.chunk_index,
                                "file_name": stmt.excluded.file_name,
                                "chunk_metadata": stmt.excluded.chunk_metadata,
                                "content_hash": stmt.excluded.content_hash,
                            },
                        )
                        await session.execute(stmt)
                    else:
                        for val in chunk_values:
                            await session.merge(DocumentChunk(**val))

                # Prune any stale chunks that belonged to this document
                # but are no longer present
                if chunk_ids:
                    await session.execute(
                        delete(DocumentChunk).where(
                            DocumentChunk.document_id == doc_id,
                            DocumentChunk.id.not_in(chunk_ids),
                        )
                    )

                await session.commit()

            if db is not None:
                await _step_persist_db(db)
            else:
                async with get_db_session() as write_session:
                    await _step_persist_db(write_session)

            logger.info(
                "Document %d ('%s') successfully indexed with %d chunks.",
                doc_id,
                filename,
                len(chunks),
            )
            return {
                "status": "completed",
                "document_id": doc_id,
                "kb_id": kb_id,
                "total_chunks": len(chunks),
                "file_name": filename,
            }

        except Exception as exc:
            err_msg = str(exc)
            logger.error(
                "Ingestion failed for document '%s' (KB %d): %s",
                filename,
                kb_id,
                err_msg,
                exc_info=True,
            )

            # -------------------------------------------------------------
            # Phase 4: Atomically Set FAILED Status in DB
            # -------------------------------------------------------------
            async def _step_fail_db(session: AsyncSession, error_text: str):
                if doc_id:
                    doc_stmt = select(Document).where(Document.id == doc_id)
                    doc_res = await session.execute(doc_stmt)
                    doc_record = doc_res.scalar_one_or_none()
                    if doc_record and doc_record.status != "INDEXED":
                        doc_record.status = "FAILED"

                if task_id:
                    if isinstance(task_id, int):
                        task_stmt = select(ProcessingTask).where(
                            ProcessingTask.id == task_id
                        )
                    else:
                        task_stmt = select(ProcessingTask).where(
                            ProcessingTask.task_id == str(task_id)
                        )
                    task_res = await session.execute(task_stmt)
                    task_record = task_res.scalar_one_or_none()
                    if task_record and task_record.status != "COMPLETED":
                        task_record.status = "FAILED"
                        task_record.error_message = error_text[:1024]

                await session.commit()

            try:
                if db is not None:
                    await _step_fail_db(db, err_msg)
                else:
                    async with get_db_session() as err_session:
                        await _step_fail_db(err_session, err_msg)
            except Exception as commit_err:
                logger.warning(
                    "Failed to save error status to DB: %s", commit_err
                )

            return {
                "status": "failed",
                "document_id": doc_id,
                "kb_id": kb_id,
                "error": err_msg,
            }

    async def _resolve_document(
        self,
        db: AsyncSession,
        doc_id_raw: Any,
        upload_id: Any,
        kb_id_raw: Any,
        filename: str,
        key: str,
        file_size: int,
        content_type: str,
    ) -> Optional[Document]:
        """
        Find existing document or create a new row with idempotent safety.
        """
        doc = None
        if isinstance(doc_id_raw, int) or (
            isinstance(doc_id_raw, str) and doc_id_raw.isdigit()
        ):
            stmt = select(Document).where(Document.id == int(doc_id_raw))
            res = await db.execute(stmt)
            doc = res.scalar_one_or_none()

        if not doc and doc_id_raw and isinstance(doc_id_raw, str):
            # Try searching Document.file_path for UUID
            stmt = select(Document).where(
                Document.file_path.ilike(f"%{doc_id_raw}%")
            )
            res = await db.execute(stmt)
            doc = res.scalars().first()

        if not doc and upload_id:
            try:
                if str(upload_id).isdigit():
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.id == int(upload_id)
                    )
                else:
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.task_id == str(upload_id)
                    )
                task_res = await db.execute(task_stmt)
                pt = task_res.scalar_one_or_none()
                if pt and pt.document_id:
                    doc_stmt = select(Document).where(
                        Document.id == pt.document_id
                    )
                    doc_res = await db.execute(doc_stmt)
                    doc = doc_res.scalar_one_or_none()
            except (ValueError, TypeError):
                pass

        kb_id = (
            int(kb_id_raw)
            if kb_id_raw
            else (doc.knowledge_base_id if doc else 0)
        )

        if not doc and key and kb_id:
            stmt = select(Document).where(
                Document.knowledge_base_id == kb_id,
                Document.file_path == key,
            )
            res = await db.execute(stmt)
            doc = res.scalar_one_or_none()

        # Derive clean filename if not provided
        resolved_filename = filename
        if not resolved_filename and key:
            base_name = os.path.basename(key)
            if "_" in base_name and len(base_name.split("_")[0]) in (32, 36):
                resolved_filename = base_name.split("_", 1)[1]
            else:
                resolved_filename = base_name

        if not doc and resolved_filename and kb_id:
            stmt = select(Document).where(
                Document.knowledge_base_id == kb_id,
                Document.file_name == resolved_filename,
            )
            res = await db.execute(stmt)
            doc = res.scalar_one_or_none()

        if not doc and kb_id:
            final_name = resolved_filename or "document.pdf"
            # Final check against unique constraint
            # (knowledge_base_id, file_name)
            stmt = select(Document).where(
                Document.knowledge_base_id == kb_id,
                Document.file_name == final_name,
            )
            res = await db.execute(stmt)
            existing_doc = res.scalar_one_or_none()
            if existing_doc:
                doc = existing_doc
                if key:
                    doc.file_path = key
                if file_size:
                    doc.file_size = file_size
                if content_type:
                    doc.content_type = content_type
                doc.status = "PROCESSING"
            else:
                final_key = key or f"kb_{kb_id}/{final_name}"
                doc = Document(
                    knowledge_base_id=kb_id,
                    file_name=final_name,
                    file_path=final_key,
                    file_size=file_size,
                    content_type=content_type,
                    file_hash=hashlib.sha256(final_name.encode()).hexdigest(),
                    status="PROCESSING",
                )
                db.add(doc)
                await db.flush()
        elif doc and key:
            doc.file_path = key
            if file_size:
                doc.file_size = file_size
            if content_type:
                doc.content_type = content_type

        return doc

    async def _resolve_task(
        self,
        db: AsyncSession,
        doc: Document,
        upload_id: Any,
        task_id_raw: str,
    ) -> ProcessingTask:
        """Find existing processing task or create a new row."""
        task = None
        if upload_id:
            try:
                if str(upload_id).isdigit():
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.id == int(upload_id)
                    )
                else:
                    task_stmt = select(ProcessingTask).where(
                        ProcessingTask.task_id == str(upload_id)
                    )
                task_res = await db.execute(task_stmt)
                task = task_res.scalar_one_or_none()
            except (ValueError, TypeError):
                pass

        if not task and task_id_raw:
            try:
                task_stmt = select(ProcessingTask).where(
                    ProcessingTask.task_id == str(task_id_raw)
                )
                task_res = await db.execute(task_stmt)
                task = task_res.scalar_one_or_none()
            except (ValueError, TypeError):
                pass

        if not task:
            stmt = (
                select(ProcessingTask)
                .where(
                    ProcessingTask.document_id == doc.id,
                    ProcessingTask.job_type == "INGEST_DOCUMENT",
                )
                .order_by(ProcessingTask.id.desc())
            )
            res = await db.execute(stmt)
            task = res.scalars().first()

        if not task:
            task = ProcessingTask(
                knowledge_base_id=doc.knowledge_base_id,
                document_id=doc.id,
                task_id=task_id_raw,
                job_type="INGEST_DOCUMENT",
                status="PROCESSING",
            )
            db.add(task)
            await db.flush()

        return task

    async def _parse_file_bytes(self, raw_bytes: bytes, filename: str):
        """Parse raw bytes via centralized parser helper."""
        return await parse_file_bytes(raw_bytes, filename)

    async def _embed_and_upsert_chunks(
        self,
        kb_id: int,
        doc_id: int,
        chunks: List[DocumentChunkDTO],
        filename: str,
    ) -> None:
        """Embed text chunks and upsert vectors into ChromaDB."""
        if not chunks:
            return

        if self.retriever is None:
            raise DocumentProcessingError(
                "Retriever is not configured for embedding generation."
            )

        chunk_texts = [c.content for c in chunks]
        all_embeddings: List[List[float]] = []

        # Sliced batch embedding
        for i in range(0, len(chunk_texts), self.batch_size):
            batch = chunk_texts[i : i + self.batch_size]  # noqa
            batch_embs = await self.retriever.embed_texts(batch)
            all_embeddings.extend(batch_embs)

        collection_name = f"kb_{kb_id}"
        await self.retriever.upsert_collection_chunks(
            collection_name=collection_name,
            ids=[c.chunk_id for c in chunks],
            embeddings=all_embeddings,
            documents=chunk_texts,
            metadatas=[
                {
                    **c.metadata,
                    "document_id": doc_id,
                    "file_name": filename,
                    "kb_id": kb_id,
                }
                for c in chunks
            ],
        )
