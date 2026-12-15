import csv
import io
import json
from datetime import datetime, timezone
from typing import List, Optional, Union

from bson import ObjectId
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.db import import_runs_col, tickets_col

app = FastAPI(
    title="Sistem Pengelolaan Tiket Bantuan (MongoDB)",
    description="REST API pengelolaan tiket bantuan multibahasa berbasis Document Database.",
    version="1.0.0",
)


def serialize_doc(doc: dict) -> dict:
    doc["_id"] = str(doc["_id"])
    meta = doc.get("import_metadata")
    if meta and isinstance(meta.get("imported_at"), datetime):
        meta["imported_at"] = meta["imported_at"].isoformat()
    return doc


def build_filter(
    type_: Optional[str],
    queue: Optional[str],
    priority: Optional[str],
    language: Optional[str],
    version: Optional[int],
    tag: Optional[str],
    q: Optional[str],
    has_answer: Optional[bool],
    missing_subject: Optional[bool],
) -> dict:
    filt = {}
    if type_:
        filt["classification.type"] = type_
    if queue:
        filt["classification.queue"] = queue
    if priority:
        filt["classification.priority"] = priority
    if language:
        filt["classification.language"] = language
    if version is not None:
        filt["classification.version"] = version
    if tag:
        filt["tags"] = tag
    if q:
        filt["$text"] = {"$search": q}
    if has_answer is True:
        filt["answer"] = {"$ne": None}
    elif has_answer is False:
        filt["answer"] = None
    if missing_subject is True:
        filt["subject"] = None
    return filt


class ClassificationIn(BaseModel):
    type: Optional[str] = None
    queue: Optional[str] = None
    priority: Optional[str] = None
    language: Optional[str] = None
    version: Optional[Union[int, str]] = None


class TicketCreate(BaseModel):
    source_dataset: str = Field(..., min_length=1)
    source_file: str = Field(default="manual_entry")
    source_row_id: int = Field(..., ge=1)
    subject: Optional[str] = None
    body: str = Field(..., min_length=1)
    answer: Optional[str] = None
    classification: ClassificationIn = ClassificationIn()
    tags: List[str] = []


class TicketUpdate(BaseModel):
    subject: Optional[str] = None
    answer: Optional[str] = None
    classification: Optional[ClassificationIn] = None
    tags: Optional[List[str]] = None


# ==================== CRUD & FILTER ====================

@app.get("/tickets")
def list_tickets(
    type: Optional[str] = None,
    queue: Optional[str] = None,
    priority: Optional[str] = None,
    language: Optional[str] = None,
    version: Optional[int] = None,
    tag: Optional[str] = None,
    q: Optional[str] = None,
    has_answer: Optional[bool] = None,
    missing_subject: Optional[bool] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    filt = build_filter(type, queue, priority, language, version, tag, q, has_answer, missing_subject)
    total = tickets_col.count_documents(filt)
    cursor = tickets_col.find(filt).skip((page - 1) * limit).limit(limit)
    items = [serialize_doc(d) for d in cursor]
    return {"total": total, "page": page, "limit": limit, "items": items}


@app.get("/tickets/export")
def export_tickets(
    format: str = Query("csv", pattern="^(csv|json)$"),
    type: Optional[str] = None,
    queue: Optional[str] = None,
    priority: Optional[str] = None,
    language: Optional[str] = None,
    version: Optional[int] = None,
    tag: Optional[str] = None,
    q: Optional[str] = None,
    has_answer: Optional[bool] = None,
    missing_subject: Optional[bool] = None,
    limit: int = Query(1000, ge=1, le=50000),
):
    filt = build_filter(type, queue, priority, language, version, tag, q, has_answer, missing_subject)
    docs = [serialize_doc(d) for d in tickets_col.find(filt).limit(limit)]

    if format == "json":
        buf = io.BytesIO(json.dumps(docs, ensure_ascii=False, indent=2).encode("utf-8"))
        return StreamingResponse(
            buf,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=tickets_export.json"},
        )

    output = io.StringIO()
    fieldnames = [
        "_id", "source_row_id", "subject", "body", "answer",
        "type", "queue", "priority", "language", "version", "tags",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for d in docs:
        c = d.get("classification") or {}
        writer.writerow({
            "_id": d["_id"],
            "source_row_id": d.get("source_row_id"),
            "subject": d.get("subject") or "",
            "body": d.get("body") or "",
            "answer": d.get("answer") or "",
            "type": c.get("type") or "",
            "queue": c.get("queue") or "",
            "priority": c.get("priority") or "",
            "language": c.get("language") or "",
            "version": c.get("version") or "",
            "tags": "|".join(d.get("tags") or []),
        })
    buf = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tickets_export.csv"},
    )


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str):
    if not ObjectId.is_valid(ticket_id):
        raise HTTPException(status_code=400, detail="Format ObjectId tidak valid")
    doc = tickets_col.find_one({"_id": ObjectId(ticket_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    return serialize_doc(doc)


@app.post("/tickets", status_code=201)
def create_ticket(payload: TicketCreate):
    doc = payload.model_dump()
    doc["import_metadata"] = {
        "import_run_id": "api_create",
        "imported_at": datetime.now(timezone.utc),
        "pii_masked": False,
        "pii_redaction_count": 0,
    }
    try:
        res = tickets_col.insert_one(doc)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal menyimpan tiket: {exc}")
    doc["_id"] = res.inserted_id
    return serialize_doc(doc)


@app.patch("/tickets/{ticket_id}")
def update_ticket(ticket_id: str, payload: TicketUpdate):
    if not ObjectId.is_valid(ticket_id):
        raise HTTPException(status_code=400, detail="Format ObjectId tidak valid")
    update_fields = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
    if not update_fields:
        raise HTTPException(status_code=400, detail="Tidak ada field yang diubah")
    res = tickets_col.update_one({"_id": ObjectId(ticket_id)}, {"$set": update_fields})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    return serialize_doc(tickets_col.find_one({"_id": ObjectId(ticket_id)}))


@app.delete("/tickets/{ticket_id}")
def delete_ticket(ticket_id: str):
    if not ObjectId.is_valid(ticket_id):
        raise HTTPException(status_code=400, detail="Format ObjectId tidak valid")
    res = tickets_col.delete_one({"_id": ObjectId(ticket_id)})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    return {"deleted": True, "ticket_id": ticket_id}


# ==================== AGREGASI (5 KUERI) ====================

@app.get("/analytics/by-type-priority")
def agg_by_type_priority():
    pipeline = [
        {
            "$group": {
                "_id": {
                    "type": {"$ifNull": ["$classification.type", "<EMPTY>"]},
                    "priority": {"$ifNull": ["$classification.priority", "<EMPTY>"]},
                },
                "count": {"$sum": 1},
            }
        },
        {"$sort": {"count": -1}},
    ]
    return list(tickets_col.aggregate(pipeline))


@app.get("/analytics/by-language")
def agg_by_language():
    pipeline = [
        {
            "$group": {
                "_id": {"$ifNull": ["$classification.language", "<EMPTY>"]},
                "total_tickets": {"$sum": 1},
                "with_answer": {
                    "$sum": {"$cond": [{"$ne": ["$answer", None]}, 1, 0]}
                },
            }
        },
        {
            "$project": {
                "language": "$_id",
                "_id": 0,
                "total_tickets": 1,
                "with_answer": 1,
                "answer_rate_pct": {
                    "$round": [
                        {"$multiply": [{"$divide": ["$with_answer", "$total_tickets"]}, 100]},
                        2,
                    ]
                },
            }
        },
        {"$sort": {"total_tickets": -1}},
    ]
    return list(tickets_col.aggregate(pipeline))


@app.get("/analytics/top-tags")
def agg_top_tags(limit: int = Query(20, ge=1, le=100)):
    pipeline = [
        {"$unwind": "$tags"},
        {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit},
        {"$project": {"tag": "$_id", "count": 1, "_id": 0}},
    ]
    return list(tickets_col.aggregate(pipeline))


@app.get("/analytics/by-queue-priority")
def agg_by_queue_priority():
    pipeline = [
        {
            "$group": {
                "_id": {"$ifNull": ["$classification.queue", "<EMPTY>"]},
                "total": {"$sum": 1},
                "high_priority": {
                    "$sum": {"$cond": [{"$eq": ["$classification.priority", "high"]}, 1, 0]}
                },
                "medium_priority": {
                    "$sum": {"$cond": [{"$eq": ["$classification.priority", "medium"]}, 1, 0]}
                },
                "low_priority": {
                    "$sum": {"$cond": [{"$eq": ["$classification.priority", "low"]}, 1, 0]}
                },
            }
        },
        {"$sort": {"total": -1}},
    ]
    return list(tickets_col.aggregate(pipeline))


@app.get("/analytics/missing-fields")
def agg_missing_fields():
    pipeline = [
        {
            "$group": {
                "_id": None,
                "total": {"$sum": 1},
                "missing_subject": {"$sum": {"$cond": [{"$eq": ["$subject", None]}, 1, 0]}},
                "missing_answer": {"$sum": {"$cond": [{"$eq": ["$answer", None]}, 1, 0]}},
                "empty_tags": {"$sum": {"$cond": [{"$eq": [{"$size": "$tags"}, 0]}, 1, 0]}},
                "pii_masked_docs": {"$sum": {"$cond": ["$import_metadata.pii_masked", 1, 0]}},
            }
        },
        {"$project": {"_id": 0}},
    ]
    res = list(tickets_col.aggregate(pipeline))
    return res[0] if res else {}


@app.get("/import-runs")
def list_import_runs():
    runs = []
    for d in import_runs_col.find().sort("started_at", -1).limit(10):
        d["_id"] = str(d["_id"])
        runs.append(d)
    return runs
