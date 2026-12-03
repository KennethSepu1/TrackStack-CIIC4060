"""TrackStack web app entry point. Run it from this folder with: streamlit run app.py"""

import streamlit as st

import api_client
import auth
import map_views
import tracking_views


def latest_pings_page() -> None:
    """Latest ping of every vehicle, on a map and in a table (#40)."""
    tracking_views.render_latest_pings(api_client.load_items)


def breadcrumb_page() -> None:
    """One vehicle's trail over a time interval (#40)."""
    tracking_views.render_breadcrumb(api_client.load_items)


def daily_ping_counts_page() -> None:
    """Number of pings recorded per UTC day (#40)."""
    tracking_views.render_daily_ping_counts(api_client.load_items)


def parking_areas_page() -> None:
    """Parking areas on a map and in a table, with a bbox filter (#39)."""
    map_views.render_parking_areas(api_client.load_items)


def road_segments_page() -> None:
    """Road segments on a map and in a table, with a bbox filter (#39)."""
    map_views.render_road_segments(api_client.load_items)


def public_pages() -> list:
    """Pages anyone can open: Login and Sign up."""
    return [
        st.Page(auth.login_page, title="Login", url_path="login", default=True),
        st.Page(auth.signup_page, title="Sign up", url_path="signup"),
    ]


def protected_pages() -> dict:
    """Pages that need a valid session, grouped by sidebar section."""
    return {
        "Tracking": [
            st.Page(latest_pings_page, title="Latest pings", url_path="latest-pings", default=True),
            st.Page(breadcrumb_page, title="Vehicle breadcrumb", url_path="breadcrumb"),
            st.Page(daily_ping_counts_page, title="Daily ping counts", url_path="daily-ping-counts"),
        ],
        "Maps": [
            st.Page(parking_areas_page, title="Parking areas", url_path="parking-areas"),
            st.Page(road_segments_page, title="Road segments", url_path="road-segments"),
        ],
    }


def run_page(page) -> None:
    """Run the selected page, and go back to login if the API rejects the session meanwhile."""
    try:
        page.run()
    except api_client.SessionExpiredError:
        auth.end_session("Your session expired. Log in again.")


def main() -> None:
    """Pick the pages for this visitor and run the selected one."""
    st.set_page_config(page_title="TrackStack", layout="wide")
    # Protected pages are registered only after the API accepts the token, so a
    # logged-out visitor cannot open them, not even by typing their URL.
    if auth.has_valid_session():
        auth.show_logout_button()
        page = st.navigation(protected_pages())
    else:
        page = st.navigation(public_pages())
    run_page(page)


main()
