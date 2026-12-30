"""Brimful station search, lifted out of FastAPI.

search_original is the loop from get_stations() in app/main.py with the OSRM
drive-time block and the non-essential result fields removed, as the brief
asks. search_bbox is the same thing with a cheap latitude/longitude box test
in front of the haversine.
"""

import math

EARTH_RADIUS_KM = 6371.0
KM_PER_MILE = 1.609344


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two points, in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two points, in miles."""
    return haversine_km(lat1, lng1, lat2, lng2) / KM_PER_MILE


def search_original(stations, lat, lng, fuel, radius):
    """Stations within radius miles that sell fuel, cheapest first."""
    found = []

    for station in stations:
        price = station["prices"].get(fuel)
        if price is None:
            continue

        distance = haversine_miles(lat, lng, station["lat"], station["lng"])
        if distance > radius:
            continue

        found.append(
            {
                "id": station["id"],
                "price": price,
                "distance_miles": round(distance, 2),
                "exact_miles": distance,
            }
        )

    found.sort(key=lambda s: (s["price"], s["distance_miles"]))
    return found


# One degree of latitude is this many miles, everywhere on the sphere.
MILES_PER_DEGREE_LAT = (math.pi / 180.0) * EARTH_RADIUS_KM / KM_PER_MILE


# Grows the box by a relative hair, so rounding in the half-width can never
# make it smaller than the circle. A box too big only sends extra stations to
# the haversine, which then rejects them on distance; a box too small would
# drop a station that belongs in the answer.
BBOX_SLACK = 1.0 + 1e-12


def bbox_for(lat: float, lng: float, radius: float):
    """A latitude/longitude box that is never smaller than the radius circle."""
    d_lat = radius / MILES_PER_DEGREE_LAT * BBOX_SLACK

    # Longitude degrees shrink towards the poles, so size the box on the
    # highest latitude it can reach. A box that touches a pole becomes the
    # whole world rather than a divide by nearly zero.
    worst_lat = min(abs(lat) + d_lat, 90.0)
    cos_worst = math.cos(math.radians(worst_lat))
    if cos_worst < 1e-9:
        d_lng = 180.0
    else:
        d_lng = min(d_lat / cos_worst * BBOX_SLACK, 180.0)

    return lat - d_lat, lat + d_lat, lng - d_lng, lng + d_lng


def search_bbox(stations, lat, lng, fuel, radius):
    """Same answers as search_original, with a box test before the trig."""
    lat_lo, lat_hi, lng_lo, lng_hi = bbox_for(lat, lng, radius)

    found = []

    for station in stations:
        price = station["prices"].get(fuel)
        if price is None:
            continue

        s_lat = station["lat"]
        if s_lat < lat_lo or s_lat > lat_hi:
            continue
        s_lng = station["lng"]
        if s_lng < lng_lo or s_lng > lng_hi:
            continue

        distance = haversine_miles(lat, lng, s_lat, s_lng)
        if distance > radius:
            continue

        found.append(
            {
                "id": station["id"],
                "price": price,
                "distance_miles": round(distance, 2),
                "exact_miles": distance,
            }
        )

    found.sort(key=lambda s: (s["price"], s["distance_miles"]))
    return found
