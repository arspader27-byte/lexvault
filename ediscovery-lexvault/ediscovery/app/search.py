from opensearchpy import OpenSearch
import logging

logger = logging.getLogger(__name__)
_client = None

INDEX_NAME = 'ediscovery_documents'

INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "matter_id": {"type": "keyword"},
            "document_id": {"type": "keyword"},
            "filename": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "original_filename": {"type": "text"},
            "file_type": {"type": "keyword"},
            "custodian": {"type": "keyword", "fields": {"text": {"type": "text"}}},
            "author": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "subject": {"type": "text"},
            "email_from": {"type": "keyword", "fields": {"text": {"type": "text"}}},
            "email_to": {"type": "text"},
            "doc_date": {"type": "date"},
            "extracted_text": {"type": "text", "analyzer": "english"},
            "review_status": {"type": "keyword"},
            "responsiveness": {"type": "keyword"},
            "privilege_status": {"type": "keyword"},
            "tags": {"type": "keyword"},
            "is_duplicate": {"type": "boolean"},
            "page_count": {"type": "integer"},
            "file_size": {"type": "long"},
        }
    },
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
        "analysis": {
            "analyzer": {
                "english": {
                    "type": "standard",
                    "stopwords": "_english_"
                }
            }
        }
    }
}

def init_search(opensearch_url):
    global _client
    try:
        _client = OpenSearch(hosts=[opensearch_url], timeout=30)
        if not _client.indices.exists(index=INDEX_NAME):
            _client.indices.create(index=INDEX_NAME, body=INDEX_MAPPING)
            logger.info(f"Created OpenSearch index: {INDEX_NAME}")
        else:
            logger.info(f"OpenSearch index exists: {INDEX_NAME}")
    except Exception as e:
        logger.warning(f"OpenSearch not available: {e}. Search will be limited.")
        _client = None

def get_client():
    return _client

def index_document(doc_dict):
    if not _client:
        return
    try:
        _client.index(
            index=INDEX_NAME,
            id=doc_dict['document_id'],
            body=doc_dict,
            refresh=True
        )
    except Exception as e:
        logger.error(f"Failed to index document: {e}")

def search_documents(matter_id, query=None, filters=None, page=1, per_page=50, sort_by='doc_date', sort_order='desc'):
    if not _client:
        return {'hits': [], 'total': 0}

    must_clauses = [{"term": {"matter_id": str(matter_id)}}]

    if query and query.strip():
        must_clauses.append({
            "multi_match": {
                "query": query,
                "fields": ["extracted_text", "subject^2", "filename^2", "author", "email_from", "email_to", "custodian"],
                "type": "best_fields",
                "fuzziness": "AUTO"
            }
        })

    filter_clauses = []
    if filters:
        if filters.get('review_status'):
            filter_clauses.append({"term": {"review_status": filters['review_status']}})
        if filters.get('responsiveness'):
            filter_clauses.append({"term": {"responsiveness": filters['responsiveness']}})
        if filters.get('privilege_status'):
            filter_clauses.append({"term": {"privilege_status": filters['privilege_status']}})
        if filters.get('file_type'):
            filter_clauses.append({"term": {"file_type": filters['file_type']}})
        if filters.get('custodian'):
            filter_clauses.append({"term": {"custodian": filters['custodian']}})
        if filters.get('tags'):
            filter_clauses.append({"terms": {"tags": filters['tags']}})
        if filters.get('date_from') or filters.get('date_to'):
            date_range = {}
            if filters.get('date_from'):
                date_range['gte'] = filters['date_from']
            if filters.get('date_to'):
                date_range['lte'] = filters['date_to']
            filter_clauses.append({"range": {"doc_date": date_range}})
        if filters.get('exclude_duplicates'):
            filter_clauses.append({"term": {"is_duplicate": False}})

    search_body = {
        "query": {
            "bool": {
                "must": must_clauses,
                "filter": filter_clauses
            }
        },
        "highlight": {
            "fields": {
                "extracted_text": {"fragment_size": 200, "number_of_fragments": 3},
                "subject": {}
            },
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"]
        },
        "sort": [{sort_by: {"order": sort_order, "missing": "_last"}}],
        "from": (page - 1) * per_page,
        "size": per_page,
        "aggs": {
            "review_status": {"terms": {"field": "review_status"}},
            "responsiveness": {"terms": {"field": "responsiveness"}},
            "file_type": {"terms": {"field": "file_type"}},
            "custodian": {"terms": {"field": "custodian", "size": 50}},
            "privilege": {"terms": {"field": "privilege_status"}},
        }
    }

    try:
        result = _client.search(index=INDEX_NAME, body=search_body)
        hits = []
        for hit in result['hits']['hits']:
            doc = hit['_source']
            doc['_score'] = hit.get('_score')
            doc['_highlights'] = hit.get('highlight', {})
            hits.append(doc)
        return {
            'hits': hits,
            'total': result['hits']['total']['value'],
            'aggregations': result.get('aggregations', {})
        }
    except Exception as e:
        logger.error(f"Search error: {e}")
        return {'hits': [], 'total': 0}

def delete_document(document_id):
    if not _client:
        return
    try:
        _client.delete(index=INDEX_NAME, id=str(document_id), ignore=[404])
    except Exception as e:
        logger.error(f"Failed to delete from index: {e}")

def delete_matter_documents(matter_id):
    if not _client:
        return
    try:
        _client.delete_by_query(
            index=INDEX_NAME,
            body={"query": {"term": {"matter_id": str(matter_id)}}}
        )
    except Exception as e:
        logger.error(f"Failed to delete matter docs from index: {e}")
