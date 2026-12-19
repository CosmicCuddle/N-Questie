"""Local 3.3.5a WorldMapArea preview, not a verified Questie marker.

Field layout and axis swap: Core a7e2b9a DBCStructure.h WorldMapAreaEntry
and DBCStores.cpp Map2ZoneCoordinates. Never infer active spawn or terrain zone.
"""
import hashlib
import math
import struct
from pathlib import Path
from quest_manager_review import ReviewError
from quest_manager_mapdata import map_candidate, SOURCE_BLOBS


def read_bounds(path):
    try:
        with Path(path).open("rb") as source:
            data = source.read(2 * 1024 * 1024 + 1)
    except OSError:
        raise ReviewError("Unable to read local WorldMapArea.dbc.") from None
    if not 20 <= len(data) <= 2 * 1024 * 1024:
        raise ReviewError("Invalid WorldMapArea.dbc size.")
    magic, count, fields, size, strings = struct.unpack_from("<4s4I", data)
    if (magic != b"WDBC" or fields != 11 or size != 44 or not 1 <= count <= 4096
            or strings < 1 or len(data) != 20 + count * size + strings
            or data[20 + count * size] != 0):
        raise ReviewError("Unsupported WorldMapArea.dbc layout.")
    rows, ids = [], set()
    for offset in range(20, 20 + count * size, size):
        rid, mid, area, name, y1, y2, x1, x2, virtual, dungeon, parent = (
            struct.unpack_from("<4I4f3i", data, offset))
        if rid in ids or name >= strings or not all(
                math.isfinite(v) for v in (y1, y2, x1, x2)):
            raise ReviewError("Malformed or duplicate WorldMapArea record.")
        ids.add(rid)
        if (area and x1 != x2 and y1 != y2 and dungeon in (-1, 0)
                and virtual in (-1, mid)):
            rows.append((rid, mid, area, y1, y2, x1, x2))
    return hashlib.sha256(data).hexdigest(), rows


def candidates(raw, rows):
    try:
        mid, x, y = int(raw["map"]), float(raw["position_x"]), float(raw["position_y"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return []
    if not math.isfinite(x) or not math.isfinite(y):
        return []
    result = []
    for rid, physical, area, y1, y2, x1, x2 in rows:
        if mid != physical:
            continue
        px, py = (y-y1)/(y2-y1)*100, (x-x1)/(x2-x1)*100
        if 0 <= px <= 100 and 0 <= py <= 100:
            result.append({"worldMapAreaId": rid, "areaId": area,
                           "mapPercentX": round(px, 6), "mapPercentY": round(py, 6)})
    return sorted(result, key=lambda r: (r["areaId"], r["worldMapAreaId"]))


def attach(records, path, cancelled=lambda: False):
    digest, rows = read_bounds(path)
    for record in records:
        if cancelled():
            raise ReviewError("Import cancelled. No data changed.")
        if record["status"] != "Review required":
            continue
        record["mapEvidence"] = {"source": "Local WorldMapArea.dbc", "sha256": digest,
                                 "status": "Candidate area rectangles only",
                                 "questieMapSourceBlobs": SOURCE_BLOBS}
        record["issues"].append("Mapped rectangles are candidates, not verified terrain zones or active spawns. DBC and Questie map percentages remain distinct. No marker generated.")
        for entity in record.get("dependencies", []):
            for spawn in entity.get("spawns", []):
                if cancelled():
                    raise ReviewError("Import cancelled. No data changed.")
                if spawn["coordinateStatus"] == "unconverted":
                    points = [map_candidate(spawn["raw"], point)
                              for point in candidates(spawn["raw"], rows)]
                    spawn["mapCandidates"] = points
                    spawn["coordinateStatus"] = ("ambiguous" if len(points) > 1 else
                                                 "candidate" if points else "unverified")
    return records
