
import os
import re
from urllib.parse import urlparse, unquote

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")

app = FastAPI(title="Key2Biz Google Business Checker")

# Local development CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def clean_search_query(query: str) -> str:
    """Extract a business name from a Google Maps URL when possible."""

    if "google." not in query.lower() and "maps.app.goo.gl" not in query.lower():
        return query.strip()

    parsed = urlparse(query)

    # Extract the business name from URLs such as /maps/place/Business+Name/
    match = re.search(r"/place/([^/]+)", parsed.path)

    if match:
        return unquote(match.group(1)).replace("+", " ")

    # Shortened Maps URLs cannot be resolved by this simple extractor.
    raise HTTPException(
        status_code=400,
        detail="This Maps URL format is not supported yet. Please enter the business name instead."
    )


@app.get("/")
def home():
    return {
        "message": "Key2Biz Google Business Checker API is running"
    }


@app.get("/api/profile")
def get_business_profile(q: str = Query(..., min_length=2)):
    if not GOOGLE_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="Google Places API key is missing. Check your .env file."
        )

    search_query = clean_search_query(q)

    url = "https://places.googleapis.com/v1/places:searchText"

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_API_KEY,
        "X-Goog-FieldMask": (
            "places.id,"
            "places.displayName,"
            "places.formattedAddress,"
            "places.primaryTypeDisplayName,"
            "places.nationalPhoneNumber,"
            "places.websiteUri,"
            "places.rating,"
            "places.userRatingCount,"
            "places.googleMapsUri,"
            "places.regularOpeningHours,"
            "places.editorialSummary,"
            "places.types"
        )
    }

    payload = {
        "textQuery": search_query,
        "pageSize": 5
    }

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=20
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Google Places API error: {response.text}"
            )

        data = response.json()
        places = data.get("places", [])

        if not places:
            return {
                "found": False,
                "message": "No matching business found."
            }

        # Use the first matching result for now.
        place = places[0]

        name = place.get("displayName", {}).get("text", "")
        category = place.get("primaryTypeDisplayName", {}).get("text", "")

        opening_hours = place.get("regularOpeningHours", {})
        hours = opening_hours.get("weekdayDescriptions", [])

        description = place.get("editorialSummary", {}).get("text", "")

        business_types = place.get("types", [])

        profile = {
            "name": name,
            "category": category,
            "address": place.get("formattedAddress", ""),
            "phone": place.get("nationalPhoneNumber", ""),
            "website": place.get("websiteUri", ""),
            "rating": place.get("rating", 0),
            "reviews": place.get("userRatingCount", 0),
            "mapsUrl": place.get("googleMapsUri", ""),
            "hours": hours,
            "description": description,
            "photos": False,
            "services": bool(business_types),
            "consistent": False
        }

        return {
            "found": True,
            "profile": profile
        }

    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not connect to Google Places API: {str(error)}"
        )


