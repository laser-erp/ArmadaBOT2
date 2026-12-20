"""routePoints для заказа АРМАДЫ из нескольких точек заявки."""
from utils.zayavka_points import addresses


def route_points(fields):
    out = []
    for kind, key, singular in (('loading', 'loadPoints', 'load'), ('unloading', 'unloadPoints', 'unload')):
        for address in addresses(fields, key, singular):
            out.append({'kind': kind, 'address': address})
    return out
