"""Автоназначение водителя и машины в заказе АРМАДЫ при отправке заявки из бота.

Берём водителя из meta.rider_name и машину из fields.car; ищем их в Армаде по
текущему состоянию пространства и назначаем в заказ. Если заказ уже закрыт/начат
или назначен другому — не трогаем.
"""
import logging
import re
import threading

from utils import armada_sync
from utils import zayavka_store


def _norm_name(s):
    return " ".join(str(s or "").replace("ё", "е").lower().split())


def _norm_plate(s):
    return re.sub(r"[\s\-]", "", str(s or "").replace("ё", "е")).upper()


def _space_payload():
    sid = armada_sync.space_id()
    d = armada_sync._call("GET", f"/admin/super/spaces/{sid}/state") or {}
    return d.get("payload") or {}


def _find_driver(payload, name):
    for d in payload.get("drivers") or []:
        if _norm_name(d.get("name")) == _norm_name(name):
            return d
    return None


def _find_vehicle(payload, car):
    key = _norm_plate(car)
    if not key:
        return None
    for v in payload.get("vehicles") or []:
        if _norm_plate(v.get("plate")) == key:
            return v
    return None


def assign(zid):
    meta = zayavka_store.load(zid)
    if not meta:
        return {"ok": False, "why": "no_meta"}
    rider = str(meta.get("rider_name") or "").strip()
    if not rider:
        return {"ok": False, "why": "no_rider"}
    oid = str(meta.get("armada_order_id") or "").strip()
    if not oid:
        try:
            armada_sync.push_request_draft(zid)
        except Exception:
            logging.exception("АРМАДА: автоназначение — не создали черновик %s", zid)
        meta = zayavka_store.load(zid)
        oid = str(meta.get("armada_order_id") or "").strip()
    if not oid:
        return {"ok": False, "why": "no_order"}
    try:
        order = armada_sync._get_order(oid)
    except Exception as e:
        return {"ok": False, "why": str(e)[:200]}
    if order.get("closedAt") or order.get("cancelledAt") or order.get("startOdometer") is not None:
        return {"ok": False, "why": "order_started"}
    if order.get("driverName") and _norm_name(order.get("driverName")) != _norm_name(rider):
        return {"ok": False, "why": "other_driver"}
    payload = _space_payload()
    driver = _find_driver(payload, rider)
    if not driver:
        return {"ok": False, "why": "driver_not_found"}
    vehicle = _find_vehicle(payload, (meta.get("fields") or {}).get("car"))
    order["executorType"] = "own"
    order["driverId"] = driver.get("id")
    order["driverName"] = driver.get("name") or rider
    order["driverPhone"] = driver.get("phone") or order.get("driverPhone") or ""
    order["ownFleetDriverId"] = driver.get("id")
    if vehicle:
        order["vehicleId"] = vehicle.get("id")
        order["vehiclePlate"] = vehicle.get("plate") or order.get("vehiclePlate") or ""
    armada_sync._call("PATCH", f"/admin/orders/{oid}", {"order": order})
    return {"ok": True, "id": oid, "driver": order["driverName"], "vehicle": order.get("vehiclePlate") or ""}


def assign_bg(zid):
    def run():
        try:
            r = assign(zid)
            if not r.get("ok"):
                logging.info("АРМАДА: автоназначение %s не выполнено: %s", zid, r.get("why"))
        except Exception:
            logging.exception("АРМАДА: автоназначение %s", zid)
    threading.Thread(target=run, daemon=True).start()
