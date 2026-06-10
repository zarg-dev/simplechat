# test_upload_dlp_ingestion_integration.py
#!/usr/bin/env python3
"""
Functional test for upload DLP ingestion integration.
Version: 0.241.010
Implemented in: 0.241.010

This test ensures upload DLP blocks stop before embeddings/search indexing and
redacted text is the only text passed into embedding/index payload construction.
"""

import ast
import os
import sys


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT_DIR, "application", "single_app")
FUNCTIONS_DOCUMENTS_FILE = os.path.join(APP_DIR, "functions_documents.py")
sys.path.insert(0, APP_DIR)


RAW_VALUE = "123-45-6789"


def read_file_text(path):
    with open(path, "r", encoding="utf-8") as file_handle:
        return file_handle.read()


def extract_function_source(source_text, function_name):
    parsed = ast.parse(source_text, filename=FUNCTIONS_DOCUMENTS_FILE)
    for node in ast.walk(parsed):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            return ast.get_source_segment(source_text, node)
    raise AssertionError(f"Function {function_name} not found")


def test_upload_helper_blocks_before_returning_to_ingestion_paths():
    """The shared upload DLP evaluator should raise before callers can embed blocked text."""
    print("Testing upload DLP block gate...")
    source = read_file_text(FUNCTIONS_DOCUMENTS_FILE)
    helper_source = extract_function_source(source, "_evaluate_upload_dlp_text")

    record_index = helper_source.find("_record_upload_dlp_result(")
    block_index = helper_source.find('if not result.get("upload_allowed", True):')
    raise_index = helper_source.find('raise ValueError("Upload content blocked by DLP policy.")')
    return_index = helper_source.find("return result")

    assert record_index != -1, "DLP result should be recorded before block handling"
    assert block_index > record_index, "Block gate should run after safe metadata is recorded"
    assert raise_index > block_index, "Blocked upload should raise a policy error"
    assert return_index > raise_index, "Allowed result should return only after the block gate"


def test_single_chunk_uses_sanitized_text_for_embedding_and_indexing():
    """save_chunks should generate embeddings and search documents from sanitized text."""
    print("Testing single chunk sanitized text flow...")
    source = read_file_text(FUNCTIONS_DOCUMENTS_FILE)
    save_chunks_source = extract_function_source(source, "save_chunks")

    dlp_index = save_chunks_source.find("_evaluate_upload_dlp_text(")
    sanitized_index = save_chunks_source.find('sanitized_chunk_text = upload_dlp_result.get("sanitized_text", enhanced_chunk_text)')
    embedding_index = save_chunks_source.find("generate_embedding(sanitized_chunk_text)")
    index_payload_index = save_chunks_source.find('"chunk_text": sanitized_chunk_text')

    assert dlp_index != -1
    assert sanitized_index > dlp_index
    assert embedding_index > sanitized_index
    assert index_payload_index > embedding_index
    assert "generate_embedding(page_text_content)" not in save_chunks_source
    assert RAW_VALUE not in save_chunks_source


def test_batch_chunks_use_sanitized_text_for_batch_embeddings_and_indexing():
    """save_chunks_batch should batch only sanitized chunk text."""
    print("Testing batch chunk sanitized text flow...")
    source = read_file_text(FUNCTIONS_DOCUMENTS_FILE)
    batch_source = extract_function_source(source, "save_chunks_batch")

    dlp_index = batch_source.find("_evaluate_upload_dlp_text(")
    sanitized_index = batch_source.find("sanitized_chunk_info['page_text_content']")
    texts_index = batch_source.find("texts = [c['page_text_content'] for c in sanitized_chunks_data]")
    embedding_index = batch_source.find("generate_embeddings_batch(texts)")
    payload_index = batch_source.find('"chunk_text": enhanced_chunk_text')

    assert dlp_index != -1
    assert sanitized_index > dlp_index
    assert texts_index > sanitized_index
    assert embedding_index > texts_index
    assert payload_index > embedding_index
    assert "texts = [c['page_text_content'] for c in chunks_data]" not in batch_source
    assert "dlp_metadata" in batch_source


def test_video_chunks_use_sanitized_transcript_and_ocr_text():
    """save_video_chunk should sanitize transcript and OCR text before embedding/search."""
    print("Testing video chunk sanitized text flow...")
    source = read_file_text(FUNCTIONS_DOCUMENTS_FILE)
    video_source = extract_function_source(source, "save_video_chunk")

    transcript_dlp_index = video_source.find("transcript_dlp_result = _evaluate_upload_dlp_text(")
    transcript_sanitized_index = video_source.find(
        'sanitized_transcript_text = transcript_dlp_result.get("sanitized_text", page_text_content)'
    )
    ocr_dlp_index = video_source.find("ocr_dlp_result = _evaluate_upload_dlp_text(")
    ocr_sanitized_index = video_source.find(
        'sanitized_ocr_text = ocr_dlp_result.get("sanitized_text", ocr_chunk_text)'
    )
    embedding_index = video_source.find("generate_embedding(sanitized_transcript_text)")
    transcript_payload_index = video_source.find('"chunk_text":           sanitized_transcript_text')
    ocr_payload_index = video_source.find('"video_ocr_chunk_text": sanitized_ocr_text')

    assert transcript_dlp_index != -1
    assert transcript_sanitized_index > transcript_dlp_index
    assert ocr_dlp_index > transcript_sanitized_index
    assert ocr_sanitized_index > ocr_dlp_index
    assert embedding_index > ocr_sanitized_index
    assert transcript_payload_index > embedding_index
    assert ocr_payload_index > embedding_index


def test_upload_dlp_metadata_is_counts_only():
    """Upload DLP metadata should store summaries, not raw detector matches."""
    print("Testing upload DLP metadata safety...")
    from functions_dlp import evaluate_upload_content

    result = evaluate_upload_content(
        f"employee ssn {RAW_VALUE}",
        settings={
            "enable_dlp_control_plane": True,
            "enable_upload_dlp": True,
            "upload_dlp_mode": "redact",
        },
        context={"document_id": "doc-1", "workspace_scope": "personal"},
    )

    metadata = result["dlp_metadata"]
    assert metadata["entity_counts"] == {"US_SSN": 1}
    assert metadata["total_replacements"] == 1
    assert RAW_VALUE not in repr(metadata)
    assert "matches" not in metadata
    assert "raw_matches" not in metadata


if __name__ == "__main__":
    tests = [
        test_upload_helper_blocks_before_returning_to_ingestion_paths,
        test_single_chunk_uses_sanitized_text_for_embedding_and_indexing,
        test_batch_chunks_use_sanitized_text_for_batch_embeddings_and_indexing,
        test_video_chunks_use_sanitized_transcript_and_ocr_text,
        test_upload_dlp_metadata_is_counts_only,
    ]

    try:
        for test in tests:
            test()
        print(f"All {len(tests)} upload DLP ingestion integration tests passed.")
        sys.exit(0)
    except Exception as exc:
        print(f"Test failed: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
