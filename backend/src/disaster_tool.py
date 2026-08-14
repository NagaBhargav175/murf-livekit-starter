"""Live disaster alert, weather hazard, and emergency shelter lookup tool for Rakshak.

Integrates Open-Meteo public APIs (Geocoding + Weather Forecast) for live weather,
heavy rainfall alerts, and weather hazards in Indian districts, combined with a curated
district emergency shelter and control room database.
"""

import asyncio
import json
import logging
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from livekit.agents import function_tool

logger = logging.getLogger("agent.disaster_tool")

# Curated Indian District Emergency Shelter Registry.
#
# "geo" is the settlement to ask Open-Meteo about, which is not always the
# district. Open-Meteo indexes populated places, so "Wayanad" — a district, not a
# town — returns nothing, while Meppadi, where the shelter actually is, resolves
# fine. Without this the Wayanad entry got a real shelter and no weather at all.
DISTRICT_SHELTERS = {
    "rampur": {
        "name": "Rampur District Emergency Relief Center",
        "district": "Rampur, Uttar Pradesh",
        "geo": "Rampur, Uttar Pradesh",
        "shelter_address": "Government Inter College Ground, Civil Lines, Rampur",
        "capacity": "500 people",
        "status": "Operational & Active",
        "helpline": "0595-2350001 / 1078",
    },
    "patna": {
        "name": "Patna Flood Relief Camp & Shelter",
        "district": "Patna, Bihar",
        "geo": "Patna",
        "shelter_address": "Moin-ul-Haq Stadium & Disaster Management Center, Rajendra Nagar, Patna",
        "capacity": "1200 people",
        "status": "Operational & Active",
        "helpline": "0612-2210107 / 1078",
    },
    "wayanad": {
        "name": "Wayanad Landslide Relief Center",
        "district": "Wayanad, Kerala",
        # The district itself does not geocode; the shelter's own town does.
        "geo": "Meppadi",
        "shelter_address": "St. Joseph Higher Secondary School Ground, Meppadi, Wayanad",
        "capacity": "800 people",
        "status": "Operational & Active",
        "helpline": "04936-204151 / 1078",
    },
    "shimla": {
        "name": "Shimla Weather & Emergency Shelter",
        "district": "Shimla, Himachal Pradesh",
        "geo": "Shimla",
        "shelter_address": "Community Hall & Red Cross Center, Ridge, Shimla",
        "capacity": "350 people",
        "status": "Operational & Active",
        "helpline": "0177-2800880 / 1078",
    },
    "chennai": {
        "name": "Chennai Cyclone & Flood Relief Shelter",
        "district": "Chennai, Tamil Nadu",
        "geo": "Chennai",
        "shelter_address": "GCC Community Hall, T. Nagar & Velachery Relief Camps",
        "capacity": "1500 people",
        "status": "Operational & Active",
        "helpline": "044-25619206 / 1078",
    },
    "mumbai": {
        "name": "Mumbai Heavy Rain Relief Shelter",
        "district": "Mumbai, Maharashtra",
        "geo": "Mumbai",
        "shelter_address": "BMC Emergency Control & Relief Hall, Dadar West, Mumbai",
        "capacity": "1000 people",
        "status": "Operational & Active",
        "helpline": "022-22694725 / 1916 / 1078",
    },
}


# Devanagari district names, mapped to the Roman spellings the geocoding API and
# the shelter registry both expect.
#
# This is not decoration. Rakshak's prompt tells her to write in Devanagari, so
# when a caller says "पटना" that is exactly what arrives here — and Open-Meteo
# returns nothing for it under language=en, and DISTRICT_SHELTERS is keyed on
# "patna". Without this map a Hindi caller silently got no live weather and a
# fabricated shelter address, on a Hindi helpline. Weighted towards the
# flood-, landslide- and cyclone-prone districts this agent actually serves.
DEVANAGARI_DISTRICTS = {
    # The curated shelter registry
    "पटना": "Patna",
    "रामपुर": "Rampur",
    "वायनाड": "Wayanad",
    "शिमला": "Shimla",
    "चेन्नई": "Chennai",
    "चेन्नै": "Chennai",
    "मुंबई": "Mumbai",
    "मुम्बई": "Mumbai",
    # Bihar and eastern UP — the Kosi and Ganga flood belt
    "मुजफ्फरपुर": "Muzaffarpur",
    "मुज़फ़्फ़रपुर": "Muzaffarpur",
    "भागलपुर": "Bhagalpur",
    "दरभंगा": "Darbhanga",
    "गया": "Gaya",
    "सीतामढ़ी": "Sitamarhi",
    "गोरखपुर": "Gorakhpur",
    "वाराणसी": "Varanasi",
    "बनारस": "Varanasi",
    "लखनऊ": "Lucknow",
    "कानपुर": "Kanpur",
    "प्रयागराज": "Prayagraj",
    "इलाहाबाद": "Prayagraj",
    # Assam and the north-east
    "गुवाहाटी": "Guwahati",
    "डिब्रूगढ़": "Dibrugarh",
    "सिलचर": "Silchar",
    # Odisha and West Bengal — cyclone coast
    "भुवनेश्वर": "Bhubaneswar",
    "कटक": "Cuttack",
    "पुरी": "Puri",
    "बालासोर": "Balasore",
    "कोलकाता": "Kolkata",
    "हावड़ा": "Howrah",
    # Uttarakhand and Himachal — landslides and cloudbursts
    "देहरादून": "Dehradun",
    "हरिद्वार": "Haridwar",
    "ऋषिकेश": "Rishikesh",
    "चमोली": "Chamoli",
    "जोशीमठ": "Joshimath",
    "उत्तरकाशी": "Uttarkashi",
    "रुद्रप्रयाग": "Rudraprayag",
    "केदारनाथ": "Kedarnath",
    "मंडी": "Mandi",
    "कुल्लू": "Kullu",
    "धर्मशाला": "Dharamshala",
    # Kerala and the south-west
    "कोच्चि": "Kochi",
    "कोझिकोड": "Kozhikode",
    "इडुक्की": "Idukki",
    "तिरुवनंतपुरम": "Thiruvananthapuram",
    "अलपुझा": "Alappuzha",
    # Other metros and large districts
    "दिल्ली": "Delhi",
    "नई दिल्ली": "New Delhi",
    "बेंगलुरु": "Bengaluru",
    "बैंगलोर": "Bengaluru",
    "हैदराबाद": "Hyderabad",
    "अहमदाबाद": "Ahmedabad",
    "सूरत": "Surat",
    "वडोदरा": "Vadodara",
    "पुणे": "Pune",
    "नागपुर": "Nagpur",
    "नासिक": "Nashik",
    "ठाणे": "Thane",
    "जयपुर": "Jaipur",
    "भोपाल": "Bhopal",
    "इंदौर": "Indore",
    "रायपुर": "Raipur",
    "रांची": "Ranchi",
    "विशाखापत्तनम": "Visakhapatnam",
    "अमरावती": "Amaravati",
    "श्रीनगर": "Srinagar",
    "जम्मू": "Jammu",
    "चंडीगढ़": "Chandigarh",
    "लुधियाना": "Ludhiana",
    "अमृतसर": "Amritsar",
}


class DistrictNotFoundError(LookupError):
    """The place name could not be resolved — which is not a server failure.

    Kept distinct from a network error on purpose. Telling a caller the weather
    service is down when in fact we did not recognise their village sends them
    away instead of asking them for a nearby town, and Day 8 records it as a
    tool failure when the tool worked perfectly.
    """


def _has_devanagari(text: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in text)


def _romanised(district_name: str) -> str | None:
    """The Roman spelling of a Devanagari district, if we know one.

    Substring matching in both directions, because the model may send
    "पटना, बिहार" or just "पटना".
    """
    text = district_name.strip()
    if not _has_devanagari(text):
        return None
    for deva, roman in DEVANAGARI_DISTRICTS.items():
        if deva in text:
            return roman
    return None


def _shelter_lookup_key(district_name: str) -> str:
    """What to match against the shelter registry: Roman, lowercase, trimmed."""
    return (_romanised(district_name) or district_name).strip().lower()


def _get_shelter_info(district_name: str) -> dict:
    """The shelter for a district, and whether it is a real one.

    ``curated`` is the load-bearing field. A curated entry is a real address that
    may be read out to a frightened person; the generic fallback is a plausible
    shape with no building behind it, and must never be read out as though a
    rescue were waiting there.
    """
    key = _shelter_lookup_key(district_name)
    for d_key, info in DISTRICT_SHELTERS.items():
        if d_key in key or key in d_key:
            return {**info, "curated": True}
    # Default shape for unlisted districts. Named in Roman where we can, so a
    # Hindi caller is not read back a half-transliterated address.
    label = (_romanised(district_name) or district_name).title()
    return {
        "name": f"{label} District Relief Center",
        "district": label,
        "geo": None,
        "shelter_address": f"Central Government Higher Secondary School, Main Market, {label}",
        "capacity": "400 people",
        "status": "Active / Standby",
        "helpline": "1078 / 112",
        "curated": False,
    }


def _geocode_once(name: str, language: str) -> list | None:
    """One geocoding attempt. Returns the results list, or None if there were none.

    Network and decoding errors are left to propagate — they mean the service is
    unreachable, which is a different thing from a name it does not know.
    """
    geo_url = (
        f"https://geocoding-api.open-meteo.com/v1/search"
        f"?name={urllib.parse.quote(name)}&count=1&language={language}&format=json"
    )
    req = urllib.request.Request(
        geo_url, headers={"User-Agent": "RakshakDisasterAgent/1.0"}
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        geo_data = json.loads(response.read().decode())
    return geo_data.get("results") or None


def _geocode(district_name: str, geo_hint: str | None = None) -> tuple[list, str]:
    """Resolve a district however it was spelled, and say which spelling worked.

    Attempts run cheapest and most reliable first, and stop at the first hit:

    1. The registry's own ``geo`` hint, for a curated district. This is the only
       attempt guaranteed to name a place Open-Meteo actually indexes.
    2. The Roman alias, if the name came in Devanagari and we know one.
    3. The name as given, in English. The ordinary path.
    4. The name as given, in Hindi. Open-Meteo indexes some Indian districts
       under their Devanagari names and not others — पटना, शिमला and चेन्नई
       resolve this way, रामपुर and वायनाड do not — so this is a real rescue for
       a district we have no alias for, and cheap when it fails.
    """
    attempts: list[tuple[str, str]] = []
    if geo_hint:
        attempts.append((geo_hint, "en"))
    roman = _romanised(district_name)
    if roman:
        attempts.append((roman, "en"))
    attempts.append((district_name, "en"))
    if _has_devanagari(district_name):
        attempts.append((district_name, "hi"))

    seen: set[tuple[str, str]] = set()
    for attempt in attempts:
        if attempt in seen:
            continue
        seen.add(attempt)
        results = _geocode_once(*attempt)
        if results:
            return results, attempt[0]

    raise DistrictNotFoundError(
        f"District location '{district_name}' not found in geocoding API"
    )


def _fetch_live_weather_sync(district_name: str, geo_hint: str | None = None) -> dict:
    """Fetch live geocoding & weather data from Open-Meteo API synchronously."""
    # Step 1: Geocoding
    results, _resolved_query = _geocode(district_name, geo_hint)

    lat = results[0]["latitude"]
    lon = results[0]["longitude"]
    resolved_name = results[0].get("name", district_name)
    country = results[0].get("country", "")

    # Step 2: Weather & Rainfall Forecast
    weather_url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m"
        f"&timezone=auto"
    )
    req_w = urllib.request.Request(
        weather_url, headers={"User-Agent": "RakshakDisasterAgent/1.0"}
    )
    with urllib.request.urlopen(req_w, timeout=5) as response_w:
        w_data = json.loads(response_w.read().decode())

    current = w_data.get("current", {})
    temp = current.get("temperature_2m", 0)
    precip = current.get("precipitation", 0)
    wind = current.get("wind_speed_10m", 0)
    code = current.get("weather_code", 0)

    # Determine alert level based on real weather metrics
    alerts = []
    if precip > 25 or code in [63, 65, 81, 82]:
        alerts.append(
            "HEAVY RAINFALL ALERT (भारी बारिश की चेतावनी - जलभराव और बाढ़ का खतरा)"
        )
    elif precip > 5:
        alerts.append("MODERATE RAINFALL (मध्यम बारिश की सूचना)")

    if wind > 40 or code in [95, 96, 99]:
        alerts.append("HIGH WIND / STORM WARNING (तेज़ हवा और आंधी की चेतावनी)")

    if temp > 40:
        alerts.append("HEATWAVE WARNING (भीषण गर्मी / लू की चेतावनी)")

    if not alerts:
        alerts.append("NO EXTREME WEATHER ALERT (सामान्य मौसम परिस्थिति)")

    alert_summary = "; ".join(alerts)

    return {
        "resolved_name": resolved_name,
        "country": country,
        "latitude": lat,
        "longitude": lon,
        "temp_celsius": temp,
        "precipitation_mm": precip,
        "wind_speed_kmh": wind,
        "alert_summary": alert_summary,
    }


@function_tool
async def lookup_district_disaster_info(district: str) -> str:
    """Look up live disaster alert status, weather conditions, rainfall, and nearest emergency relief shelter for a district or city in India.

    Call this when the caller asks about current disaster status, weather alerts, flood/rain/cyclone warnings, or emergency relief shelters in their district or location.
    You can also call this using the district remembered from recall_caller if the caller asks for weather or shelter info without naming their location again.

    Args:
        district: District or city name in India (e.g. Rampur, Patna, Wayanad,
            Shimla, Chennai, Mumbai). Write it in Roman letters even though you
            speak to the caller in Devanagari — this is a lookup key, not
            something the caller hears. Devanagari is understood for common
            districts, but Roman resolves far more of them.
    """
    ist_offset = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(ist_offset)
    timestamp_str = now_ist.strftime("%d %B %Y, %I:%M %p IST")

    shelter_info = _get_shelter_info(district)

    try:
        weather_data = await asyncio.to_thread(
            _fetch_live_weather_sync, district, shelter_info.get("geo")
        )
        output = (
            f"DISASTER ALERT & SHELTER LOOKUP RESULT (Live API Data):\n"
            f"- Timestamp of Data: {timestamp_str}\n"
            f"- District/City Queried: {district}\n"
            f"- Resolved Location: {weather_data['resolved_name']}, {weather_data['country']} (Lat {weather_data['latitude']}, Lon {weather_data['longitude']})\n"
            f"- Current Temperature: {weather_data['temp_celsius']}°C\n"
            f"- Rainfall / Precipitation: {weather_data['precipitation_mm']} mm\n"
            f"- Wind Speed: {weather_data['wind_speed_kmh']} km/h\n"
            f"- Disaster Weather Alert Status: {weather_data['alert_summary']}\n"
        )

        # The weather is real for anywhere Open-Meteo knows. The shelter is only
        # real for the six districts in the registry — everywhere else the entry
        # is a generated shape, and reading "Central Government Higher Secondary
        # School, Main Market" aloud to someone wading out of a flood would send
        # them to a building nobody has checked exists. So the two halves are
        # reported separately and only one of them is ever presented as a place
        # to go.
        if shelter_info["curated"]:
            output += (
                f"- Nearest Emergency Relief Shelter: {shelter_info['name']}\n"
                f"- Shelter Address: {shelter_info['shelter_address']}\n"
                f"- Shelter Capacity & Status: {shelter_info['capacity']} ({shelter_info['status']})\n"
                f"- District Emergency Helpline: {shelter_info['helpline']}\n"
                f"INSTRUCTION FOR SPOKEN RESPONSE:\n"
                f"State the weather alert status, the shelter details and the helpline "
                f"to the caller in Hindi. Mention that this data is as of "
                f"{timestamp_str}. Speak naturally and reassuringly."
            )
        else:
            output += (
                f"- Nearest Emergency Relief Shelter: NONE ON RECORD FOR THIS DISTRICT\n"
                f"- District Emergency Helpline: 1078 / 112\n"
                f"INSTRUCTION FOR SPOKEN RESPONSE:\n"
                f"The weather above is live and real — give it to the caller in "
                f"Hindi and say it is as of {timestamp_str}. But you have NO "
                f"shelter on record for this district. Do NOT name a shelter, a "
                f"school, a building or an address. Say plainly that you do not "
                f"have a specific relief centre listed for their district, and "
                f"tell them to call एक शून्य सात आठ, who hold the current list "
                f"for their area. If they need somewhere immediately, tell them "
                f"the district headquarters or the nearest government school is "
                f"where relief camps are usually opened — and say that is where "
                f"camps are usually opened, not that one is open."
            )

        logger.info(
            "Successfully fetched live disaster info for district '%s' (curated shelter: %s)",
            district,
            shelter_info["curated"],
        )
        return output
    except DistrictNotFoundError:
        # The service answered; it simply does not know this place name. Saying
        # the server is down here would be a lie, and it would send the caller
        # away instead of asking for a nearby town — which usually resolves.
        logger.info("District '%s' could not be resolved by geocoding", district)

        if shelter_info["curated"]:
            # We could not get weather, but we do hold a real address for this
            # district. Withholding it would be the worse failure of the two.
            return (
                f"DISASTER ALERT & SHELTER LOOKUP RESULT (Shelter Registry Only):\n"
                f"- Timestamp of Request: {timestamp_str}\n"
                f"- District Queried: {district}\n"
                f"- Data Source Status: SHELTER RECORD FOUND, LIVE WEATHER UNAVAILABLE FOR THIS PLACE NAME\n"
                f"- Nearest Emergency Relief Shelter: {shelter_info['name']}\n"
                f"- Shelter Address: {shelter_info['shelter_address']}\n"
                f"- Shelter Capacity & Status: {shelter_info['capacity']} ({shelter_info['status']})\n"
                f"- District Emergency Helpline: {shelter_info['helpline']}\n"
                f"INSTRUCTION FOR SPOKEN RESPONSE:\n"
                f"Give the caller the shelter name, address and helpline above — "
                f"these are real and verified. Then say plainly in Hindi that you "
                f"do not have the live weather for that place right now, and do "
                f"NOT describe the weather, the rainfall or any alert. Do not say "
                f"the server is down. Tell them to call {shelter_info['helpline']} "
                f"or एक शून्य सात आठ for current conditions."
            )

        return (
            f"DISASTER ALERT & SHELTER LOOKUP RESULT (District Not Recognised):\n"
            f"- Timestamp of Request: {timestamp_str}\n"
            f"- District Queried: {district}\n"
            f"- Data Source Status: SERVICE REACHABLE, PLACE NAME NOT RECOGNISED\n"
            f"- No live weather and no shelter record for this name.\n"
            f"INSTRUCTION FOR SPOKEN RESPONSE:\n"
            f"Do NOT tell the caller the server is down — it is working. Do NOT "
            f"read out any shelter name or address; you have none for this place "
            f"and must not invent one. Instead, tell them in Hindi that you could "
            f"not find that place, and ask them in one short question for the "
            f"nearest bigger town or district headquarters. Then look that up "
            f"instead. If they cannot name one, give them the national disaster "
            f"helpline एक शून्य सात आठ and एक एक दो."
        )
    except Exception as exc:
        logger.warning(
            "Failed to fetch live weather for '%s': %s. Returning graceful fallback.",
            district,
            exc,
        )
        header = (
            f"DISASTER ALERT & SHELTER LOOKUP RESULT (Offline Fallback):\n"
            f"- Timestamp of Request: {timestamp_str}\n"
            f"- District Queried: {district}\n"
            f"- Data Source Status: LIVE WEATHER SERVER UNREACHABLE / OFFLINE\n"
        )

        # Same rule as the live path: a cached address is only worth giving if
        # somebody put it there on purpose.
        if not shelter_info["curated"]:
            return header + (
                "- Nearest Emergency Relief Shelter: NONE ON RECORD FOR THIS DISTRICT\n"
                "INSTRUCTION FOR SPOKEN RESPONSE:\n"
                "Tell the caller in Hindi that the live weather service cannot be "
                "reached right now and that you have no relief centre on record "
                "for their district. Do NOT name a shelter, a school, a building "
                "or an address — you do not have one. Tell them to call एक शून्य "
                "सात आठ or एक एक दो, who hold the current list for their area."
            )

        return header + (
            f"- Nearest Emergency Relief Shelter (Cached): {shelter_info['name']}\n"
            f"- Shelter Address: {shelter_info['shelter_address']}\n"
            f"- Shelter Capacity & Status: {shelter_info['capacity']} ({shelter_info['status']})\n"
            f"- District Emergency Helpline: {shelter_info['helpline']}\n"
            f"INSTRUCTION FOR SPOKEN RESPONSE:\n"
            f"Inform the caller in Hindi that the live alert server is currently unreachable, but provide the cached shelter location ({shelter_info['name']}, {shelter_info['shelter_address']}) and urge them to call emergency helpline {shelter_info['helpline']} or national helpline 1078."
        )
