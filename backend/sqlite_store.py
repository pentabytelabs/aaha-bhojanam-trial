"""Small local SQLite document store implementing the Mongo subset used by this app."""
from __future__ import annotations
import asyncio
import copy
import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

_MISSING = object()

def _get(doc, path):
    parts = path.split(".")
    def walk(cur, i):
        if i == len(parts): return [cur]
        if isinstance(cur, list):
            out = []
            for v in cur: out.extend(walk(v, i))
            return out
        if not isinstance(cur, dict) or parts[i] not in cur: return [_MISSING]
        return walk(cur[parts[i]], i + 1)
    vals = walk(doc, 0)
    return vals if len(vals) > 1 else (vals[0] if vals else _MISSING)

def _cmp(value, op, expected):
    vals = value if isinstance(value, list) else [value]
    if op == "$exists": return (value is not _MISSING) == bool(expected)
    if op == "$type": return any((isinstance(v, str) if expected == "string" else False) for v in vals)
    if op == "$elemMatch":
        return isinstance(value, list) and any(_matches(v, expected) for v in value)
    if op == "$in": return any(v in expected or (isinstance(v, list) and any(x in expected for x in v)) for v in vals if v is not _MISSING)
    if op == "$nin": return not _cmp(value, "$in", expected)
    if op == "$ne": return not _cmp(value, "$eq", expected)
    if op == "$eq": return any(v == expected or (isinstance(v, list) and expected in v) for v in vals)
    if op in ("$gte", "$gt", "$lt", "$lte"):
        for v in vals:
            if v is _MISSING or v is None: continue
            try:
                result = (v >= expected) if op == "$gte" else (v > expected) if op == "$gt" else (v < expected) if op == "$lt" else (v <= expected)
                if result: return True
            except (TypeError, ValueError): pass
        return False
    raise NotImplementedError(f"SQLite adapter query operator {op}")

def _matches(doc, query):
    for key, wanted in (query or {}).items():
        if key == "$or":
            if not any(_matches(doc, q) for q in wanted): return False
            continue
        if key == "$and":
            if not all(_matches(doc, q) for q in wanted): return False
            continue
        val = _get(doc, key)
        if isinstance(wanted, dict) and any(k.startswith("$") for k in wanted):
            if not all(_cmp(val, op, exp) for op, exp in wanted.items()): return False
        elif not _cmp(val, "$eq", wanted): return False
    return True

def _set(doc, path, value):
    bits = path.split(".")
    cur = doc
    for key in bits[:-1]:
        if not isinstance(cur, dict): return
        cur = cur.setdefault(key, {})
    if isinstance(cur, dict): cur[bits[-1]] = copy.deepcopy(value)

def _project_path(doc, path):
    bits = path.split(".")

    def walk(value, remaining):
        if isinstance(value, list):
            projected = [walk(item, remaining) for item in value]
            return [item for item in projected if item is not _MISSING]
        if not isinstance(value, dict):
            return _MISSING
        key = remaining[0]
        if key not in value:
            return _MISSING
        if len(remaining) == 1:
            return {key: copy.deepcopy(value[key])}
        nested = walk(value[key], remaining[1:])
        return _MISSING if nested is _MISSING else {key: nested}

    return walk(doc, bits)


def _merge_projection(target, source):
    if isinstance(target, dict) and isinstance(source, dict):
        for key, value in source.items():
            target[key] = _merge_projection(target[key], value) if key in target else value
        return target
    if isinstance(target, list) and isinstance(source, list):
        for index, value in enumerate(source[:len(target)]):
            target[index] = _merge_projection(target[index], value)
        return target
    return target


def _project(doc, projection):
    if not projection: return copy.deepcopy(doc)
    include = [k for k, v in projection.items() if v and k != "_id"]
    if include:
        out = {}
        for key in include:
            projected = _project_path(doc, key)
            if projected is not _MISSING: _merge_projection(out, projected)
        if projection.get("_id", 1) and "_id" in doc: out["_id"] = doc["_id"]
        return out
    out = copy.deepcopy(doc)
    for key, val in projection.items():
        if val: continue
        bits = key.split("."); cur = out
        for bit in bits[:-1]: cur = cur.get(bit, {}) if isinstance(cur, dict) else {}
        if isinstance(cur, dict): cur.pop(bits[-1], None)
    return out

@dataclass
class InsertResult:
    inserted_id: str
@dataclass
class UpdateResult:
    matched_count: int
    modified_count: int
    upserted_id: str | None = None
@dataclass
class DeleteResult:
    deleted_count: int

class SQLiteDatabase:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("CREATE TABLE IF NOT EXISTS documents (collection TEXT NOT NULL, doc_key TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(collection, doc_key))")
        self.connection.commit()
        self._lock = asyncio.Lock()
        self._indexes: dict[str, list[tuple[list[tuple[str, int]], dict]]] = {}
    def __getattr__(self, name):
        if name.startswith("_"): raise AttributeError(name)
        return SQLiteCollection(self, name)
    def close(self): self.connection.close()

class SQLiteCollection:
    def __init__(self, db, name): self.db, self.name = db, name
    def _all(self):
        rows = self.db.connection.execute("SELECT payload FROM documents WHERE collection=?", (self.name,)).fetchall()
        return [json.loads(x[0]) for x in rows]
    def _save(self, doc):
        key = str(doc.get("_id") or doc.get("id") or uuid.uuid4())
        doc["_id"] = key
        self.db.connection.execute("INSERT INTO documents(collection,doc_key,payload) VALUES(?,?,?) ON CONFLICT(collection,doc_key) DO UPDATE SET payload=excluded.payload", (self.name, key, json.dumps(doc, separators=(",", ":"), ensure_ascii=False)))
    def _unique_check(self, candidate, exclude_id=None):
        for keys, options in self.db._indexes.get(self.name, []):
            if not options.get("unique"): continue
            partial = options.get("partialFilterExpression")
            if partial and not _matches(candidate, partial): continue
            values = tuple(_get(candidate, k) for k, _ in keys)
            if any(v is _MISSING for v in values): continue
            for other in self._all():
                if other.get("_id") == exclude_id: continue
                if partial and not _matches(other, partial): continue
                if tuple(_get(other, k) for k, _ in keys) == values:
                    raise DuplicateKeyError(f"duplicate key in {self.name}: {keys}")
    async def create_index(self, keys, **options):
        if isinstance(keys, str): keys = [(keys, 1)]
        elif isinstance(keys, list) and keys and isinstance(keys[0], str): keys = [(k, 1) for k in keys]
        keys = list(keys)
        self.db._indexes.setdefault(self.name, []).append((keys, options))
        return options.get("name") or "_".join(k for k, _ in keys) + "_1"
    async def index_information(self): return {}
    async def drop_index(self, name): return None
    async def insert_one(self, doc):
        async with self.db._lock:
            d = copy.deepcopy(doc); d.setdefault("_id", str(uuid.uuid4())); self._unique_check(d); self._save(d); self.db.connection.commit()
            return InsertResult(d["_id"])
    async def insert_many(self, docs):
        ids = []
        async with self.db._lock:
            try:
                for doc in docs:
                    d = copy.deepcopy(doc); d.setdefault("_id", str(uuid.uuid4())); self._unique_check(d); self._save(d); ids.append(d["_id"])
                self.db.connection.commit()
            except Exception: self.db.connection.rollback(); raise
        return type("InsertManyResult", (), {"inserted_ids": ids})()
    async def find_one(self, query=None, projection=None, sort=None):
        rows = [d for d in self._all() if _matches(d, query or {})]
        if sort: rows = _sort_rows(rows, sort)
        return _project(rows[0], projection) if rows else None
    def find(self, query=None, projection=None): return SQLiteCursor(self, query or {}, projection)
    async def count_documents(self, query): return sum(_matches(d, query or {}) for d in self._all())
    async def update_one(self, query, update, upsert=False, array_filters=None):
        async with self.db._lock:
            rows = self._all(); doc = next((d for d in rows if _matches(d, query or {})), None)
            if doc is None:
                if not upsert: return UpdateResult(0, 0)
                doc = {k: v for k, v in (query or {}).items() if not k.startswith("$") and not isinstance(v, dict)}
                doc.setdefault("_id", str(uuid.uuid4())); _apply_update(doc, update, array_filters, query, inserting=True); self._unique_check(doc); self._save(doc); self.db.connection.commit()
                return UpdateResult(0, 0, doc["_id"])
            before = copy.deepcopy(doc); _apply_update(doc, update, array_filters, query); self._unique_check(doc, doc.get("_id")); self._save(doc); self.db.connection.commit()
            return UpdateResult(1, int(doc != before))
    async def update_many(self, query, update, array_filters=None):
        async with self.db._lock:
            matched = 0
            for doc in self._all():
                if not _matches(doc, query or {}): continue
                matched += 1; _apply_update(doc, update, array_filters, query); self._unique_check(doc, doc.get("_id")); self._save(doc)
            self.db.connection.commit(); return UpdateResult(matched, matched)
    async def find_one_and_update(self, query, update, projection=None, return_document=ReturnDocument.BEFORE, upsert=False, array_filters=None):
        async with self.db._lock:
            rows = self._all(); doc = next((d for d in rows if _matches(d, query or {})), None)
            if doc is None:
                if not upsert: return None
                doc = {k: v for k, v in (query or {}).items() if not k.startswith("$") and not isinstance(v, dict)}
                doc.setdefault("_id", str(uuid.uuid4())); _apply_update(doc, update, array_filters, query, inserting=True); self._unique_check(doc); self._save(doc); self.db.connection.commit()
                return _project(doc, projection)
            before = copy.deepcopy(doc); _apply_update(doc, update, array_filters, query); self._unique_check(doc, doc.get("_id")); self._save(doc); self.db.connection.commit()
            return _project(doc if return_document == ReturnDocument.AFTER else before, projection)
    async def delete_one(self, query):
        async with self.db._lock:
            doc = next((d for d in self._all() if _matches(d, query or {})), None)
            if not doc: return DeleteResult(0)
            self.db.connection.execute("DELETE FROM documents WHERE collection=? AND doc_key=?", (self.name, str(doc["_id"]))); self.db.connection.commit(); return DeleteResult(1)
    async def delete_many(self, query):
        async with self.db._lock:
            ids = [str(d["_id"]) for d in self._all() if _matches(d, query or {})]
            self.db.connection.executemany("DELETE FROM documents WHERE collection=? AND doc_key=?", [(self.name, x) for x in ids]); self.db.connection.commit(); return DeleteResult(len(ids))
    def aggregate(self, pipeline):
        rows = self._all()
        for stage in pipeline:
            if "$match" in stage: rows = [r for r in rows if _matches(r, stage["$match"])]
            elif "$unwind" in stage:
                path = stage["$unwind"].get("path") if isinstance(stage["$unwind"], dict) else stage["$unwind"]
                path = path.lstrip("$"); new = []
                for row in rows:
                    arr = _get(row, path)
                    if isinstance(arr, list):
                        for val in arr:
                            d = copy.deepcopy(row); _set(d, path, val); new.append(d)
                rows = new
            elif "$group" in stage:
                spec = stage["$group"]; groups = {}
                for row in rows:
                    gid = _expr(row, spec.get("_id")); key = json.dumps(gid, sort_keys=True)
                    g = groups.setdefault(key, {"_id": gid})
                    for name, agg in spec.items():
                        if name == "_id": continue
                        if "$sum" in agg: g[name] = g.get(name, 0) + (_expr(row, agg["$sum"]) or 0)
                rows = list(groups.values())
            else: raise NotImplementedError(f"SQLite adapter aggregate {stage}")
        return SQLiteCursor.from_rows(rows)

class SQLiteCursor:
    def __init__(self, collection, query, projection): self.collection, self.query, self.projection, self._sort, self._limit, self._skip = collection, query, projection, [], None, 0
    @classmethod
    def from_rows(cls, rows):
        c = cls(None, {}, None); c._rows = rows; return c
    def sort(self, key, direction=None): self._sort = [(key, direction)] if isinstance(key, str) else list(key); return self
    def limit(self, n): self._limit = n; return self
    def skip(self, n): self._skip = n; return self
    def _rows_now(self):
        rows = getattr(self, "_rows", None)
        if rows is None: rows = [_project(d, self.projection) for d in self.collection._all() if _matches(d, self.query)]
        if self._sort: rows = _sort_rows(rows, self._sort)
        rows = rows[self._skip:]
        if self._limit: rows = rows[:self._limit]
        return rows
    def __aiter__(self): self._iter = iter(self._rows_now()); return self
    async def __anext__(self):
        try: return next(self._iter)
        except StopIteration: raise StopAsyncIteration

def _sort_rows(rows, sort):
    if isinstance(sort, tuple): sort = [sort]
    for key, direction in reversed(list(sort)):
        rows.sort(key=lambda d: (v is _MISSING, v if v is not _MISSING and v is not None else "") if not isinstance((v := _get(d, key)), (dict, list)) else "", reverse=direction < 0)
    return rows

def _expr(doc, expr):
    if isinstance(expr, str) and expr.startswith("$"): 
        val = _get(doc, expr[1:]); return None if val is _MISSING else val
    return expr

def _apply_update(doc, update, array_filters=None, query=None, inserting=False):
    if isinstance(update, list):
        for stage in update:
            if "$set" in stage:
                for k, v in stage["$set"].items(): _set(doc, k, _expr(doc, v))
        return
    for op, fields in update.items():
        if op == "$set":
            for path, val in fields.items():
                if ".$[" in path:
                    base, tail = path.split(".$[", 1); ident, subpath = tail.split("].", 1)
                    criteria = next((x.get(ident, {}) for x in (array_filters or [])), {})
                    arr = _get(doc, base)
                    if isinstance(arr, list):
                        for item in arr:
                            expanded = {k[len(ident)+1:] if k.startswith(ident+".") else k: v for k, v in criteria.items()}
                            if _matches(item, expanded): _set(item, subpath, val)
                elif ".$." in path:
                    base, subpath = path.split(".$.", 1); arr = _get(doc, base); criteria = {}
                    for k, v in (query or {}).items():
                        if k.startswith(base + "."): criteria[k[len(base)+1:]] = v
                    if isinstance(arr, list):
                        item = next((x for x in arr if _matches(x, criteria)), None)
                        if item is not None: _set(item, subpath, val)
                else: _set(doc, path, val)
        elif op == "$inc":
            for path, amount in fields.items():
                old = _get(doc, path); _set(doc, path, (0 if old is _MISSING else old) + amount)
        elif op == "$addToSet":
            for path, val in fields.items():
                old = _get(doc, path); arr = [] if old is _MISSING else old
                if val not in arr: arr.append(val)
                _set(doc, path, arr)
        elif op == "$setOnInsert":
            if inserting:
                for path, val in fields.items(): _set(doc, path, val)
        else: raise NotImplementedError(f"SQLite adapter update operator {op}")
