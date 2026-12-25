"""Streamlit cascading dropdown widget: Division -> District -> Upazila."""

from __future__ import annotations

from floodsense.locations import (
    Upazila,
    get_districts,
    get_divisions,
    get_upazilas,
    load_locations,
)


def select_location(st) -> Upazila:
    """Render Division -> District -> Upazila dropdowns and return the selected Upazila."""
    data = load_locations()
    divisions = get_divisions(data)
    division = st.selectbox("বিভাগ / Division", divisions)

    districts = get_districts(data, division)
    district = st.selectbox("জেলা / District", districts)

    upazilas = get_upazilas(data, division, district)
    labels = [f"{u.name_en} ({u.name_bn})" for u in upazilas]
    idx = st.selectbox(
        "উপজেলা / Upazila",
        range(len(labels)),
        format_func=lambda i: labels[i],
    )
    return upazilas[idx]
