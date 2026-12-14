import csv
import os
import re
import sys
from urllib.parse import quote_plus

import requests

# TODO parameterise this, for now not committing any keys is good enough
GEOAPIFY_KEY = os.environ.get("GEOAPIFY_KEY")
GOOGLEMAPS_KEY = os.environ.get("GOOGLEMAPS_KEY")
# easy way to skip geocoding for testing as needed
# TODO parameterise this
GEOCODE_PROVIDER = "google"

# TODO remove: ensuring that we don't spam geocode but we do test it once
GEOCODE_ONCE_ONLY = True

# TODO parameterise these filenames
csv_output_file_path = "data/summary/processed_case_metadata.csv"
MERGED_FILE_PATH = "data/summary/merged_summary_report.csv"

BAD_KEYS = ("unknown_TR_unknown_DR", "_")


def get_info_from_title(title):
    regex = (
        r"(?P<applicant>(Applicant|Appellant)(/Respondent)?)(\s)?"
        r"(?P<applicant_role>(Land(l)?ord|Tenant|Tenanst|Third Part(y|ies)|\s)(s)?)(\s)*:?(\s)*"
        r"(?P<applicant_names>.*?)(\s)*(–|vs|v|&)?(\s)*"
        r"(?P<respondent>(Respondent|Respondant|Appellant)(/Applicant)?)(\s)*"
        r"(?P<respondent_role>(Land(l)?ord|Tenant|Tenanst|Third Part(y|ies)|\s)(s)?)(\s)*:?(\s)*"
        r"(?P<respondent_names>.*)"
    )

    match = re.search(regex, title, re.IGNORECASE)
    if not match:
        print(f"Could not match {title}")
        return {
            "tenants": "",
            "tenant_role": "",
            "landlords": "",
            "landlord_role": "",
        }

    applicant = match.group("applicant")
    applicant_role = match.group("applicant_role")
    respondent = match.group("respondent")
    respondent_role = match.group("respondent_role")
    applicant_names = match.group("applicant_names")
    respondent_names = match.group("respondent_names")
    try:
        if "Tenant" in applicant_role or "Landlord" in respondent_role:
            tenants = applicant_names
            tenant_role = applicant
        if "Landlord" in applicant_role or "Tenant" in respondent_role:
            landlords = applicant_names
            landlord_role = applicant
        if "Tenant" in respondent_role or "Landlord" in applicant_role:
            tenants = respondent_names
            tenant_role = respondent
        if "Landlord" in respondent_role or "Tenant" in applicant_role:
            landlords = respondent_names
            landlord_role = respondent
        return {
            "tenants": tenants,
            "tenant_role": tenant_role,
            "landlords": landlords,
            "landlord_role": landlord_role,
        }
    except UnboundLocalError as e:
        print(f"{e}")
        print(f"{title=}")
        print(f"{match=}")
        print(
            f"{applicant_role=}\n{respondent_role=}\n{applicant_names=}\n{respondent_names=}"
        )
        return {
            "tenants": "",
            "tenant_role": "",
            "landlords": "",
            "landlord_role": "",
        }


def get_tr_dr_key(row):
    # cells can be present but empty, so use falsiness
    tr_no = row.get("TR No.") or "unknown_TR"
    dr_no = row.get("DR No.") or "unknown_DR"
    return f"{tr_no}_{dr_no}"


def get_lat_lon_geoapify(address):
    if GEOAPIFY_KEY:
        print(f"[GEOAPIFY] Attempting to geocode address {address}!")
        url = "https://api.geoapify.com/v1/geocode/search"
        params = {
            "text": address + ", Ireland",
            "apiKey": GEOAPIFY_KEY,
        }

        prop = {}

        resp = requests.get(url=url, params=params)
        data = resp.json()
        if data.get("type") == "FeatureCollection":
            results = data.get("features", [])
            if len(results) == 1:
                result = results[0]
                prop = result.get("properties")
            else:
                print(f"Got multiple results for {address}!")
                print(results)

        lat = prop.get("lat")
        lon = prop.get("lon")
        print("lat", lat, "lon", lon)
        sys.exit(0)
        return lat, lon
    else:
        print(
            f"GEOAPIFY_KEY not set in environment, not attempting to geocode address {address}!"
        )


def get_lat_lon_google(address):
    if GOOGLEMAPS_KEY:
        print(f"[GOOGLEMAPS] Attempting to geocode address {address}!")
        urlencoded_address = quote_plus(f"{address}")  # append ", Ireland"?
        url = f"https://geocode.googleapis.com/v4/geocode/address/{urlencoded_address}"
        params = {
            "key": GOOGLEMAPS_KEY,
        }

        prop = {}

        resp = requests.get(url=url, params=params)
        data = resp.json()
        results = data.get("results", [])
        if results:
            if len(results) == 1:
                result = results[0]
                loc = result.get("location")
            else:
                print(f"Got MULTIPLE results for {address}!")
                print(results)
        else:
            print(f"Got NO results for {address}!")
            print(results)

        lat = loc.get("latitude")
        lon = loc.get("longitude")
        print("lat", lat, "lon", lon)
        return lat, lon
    else:
        print(
            f"GOOGLEMAPS_KEY not set in environment, not attempting to geocode address {address}!"
        )


def get_lat_lon(address):
    if GEOCODE_PROVIDER == "geoapify":
        return get_lat_lon_geoapify(address)
    elif GEOCODE_PROVIDER == "google":
        return get_lat_lon_google(address)
    else:
        print(f"GEOCODE_PROVIDER not set, not geocoding address {address}.")
        return None, None


def grab_extra_data(merged_summary_file_path):
    extra_data = {}
    with open(merged_summary_file_path, "r", encoding="utf-8") as summ_file:
        csv_reader = csv.DictReader(summ_file)

        TODO_JAMES_REMOVE = True

        for r in csv_reader:
            key = get_tr_dr_key(r)
            if key in BAD_KEYS:
                print("no good key on this row: {r.get('Title')} {key}")
                continue
            else:
                print(f"Key: {key}")
                geocode = ""
                keywords = r.get("Keywords", "")
                address = r.get("Address", "")

                extra_data[key] = {
                    "Keywords": keywords,
                    "Address": address,
                    "Key": key,
                }
    return extra_data


def read_case_metadata(file_path):
    global GEOCODE_ONCE_ONLY
    extra_data = grab_extra_data(MERGED_FILE_PATH)
    output_rows = []
    with open(file_path, "r", encoding="utf-8") as case_metadata:
        csv_reader = csv.DictReader(case_metadata)
        for r in csv_reader:
            output_row = []
            key = get_tr_dr_key(r)
            if key in BAD_KEYS:
                row_extra_data = {}
            else:
                row_extra_data = extra_data.get(key, {})

            if row_extra_data:
                address = row_extra_data.get("Address")
                geocode = ""
                if address:
                    print(f"Found address `{address}` for row {key}!")
                    if GEOCODE_ONCE_ONLY:
                        print(f"[TEST] geocoding {address} ONLY")
                        lat, lon = get_lat_lon(address)
                        # TODO remove
                        GEOCODE_ONCE_ONLY = False
                        geocode = f"{lat}, {lon}"
                    else:
                        print(f"[TEST] not geocoding {address} for spam/test reasons")
                        geocode = "no geocode attempted"
                row_extra_data["Geocode"] = geocode
            else:
                print(
                    f"No extra data found for this row: {r.get('Title')} (Key: {key})"
                )

            t = r.get("Title")
            t_info = get_info_from_title(t)

            row_key = row_extra_data.get("Key")
            if row_key and row_key in BAD_KEYS:
                row_key = f"bad key {row_key}"

            output_row.extend(
                [
                    t_info["tenants"],
                    t_info["tenant_role"],
                    t_info["landlords"],
                    t_info["landlord_role"],
                    r.get("Upload Date"),
                    r.get("Subject"),
                    r.get("Determination"),
                    r.get("DR No."),
                    r.get("Determination Doc"),
                    r.get("Tribunal"),
                    r.get("TR No."),
                    r.get("Tribunal Doc"),
                    row_extra_data.get("Keywords", "no keywords found"),
                    row_extra_data.get("Address", "no address found"),
                    row_extra_data.get("Geocode", "no geocode found"),
                    row_key,
                ]
            )
            output_rows.append(output_row)
    with open(csv_output_file_path, mode="a", newline="", encoding="utf-8") as csv_file:
        csv_writer = csv.writer(csv_file)
        for r in output_rows:
            csv_writer.writerow(r)


def process_case_metadata(file_paths):
    # Write CSV header
    with open(csv_output_file_path, mode="w", newline="", encoding="utf-8") as csv_file:
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(
            [
                "Tenant Name(s)",
                "Tenant Role",
                "Landlord Name(s)",
                "Landlord Role",
                "Upload Date",
                "Subject",
                "Determination",
                "DR No.",
                "Determination Doc",
                "Tribunal",
                "TR No.",
                "Tribunal Doc",
                "Keywords",
                "Address",
                "Geocode",
                "Key",
            ]
        )

    for file_path in file_paths:
        print(f"Processing: {file_path}")
        read_case_metadata(file_path)


if __name__ == "__main__":
    if len(sys.argv) >= 2:
        process_case_metadata(sys.argv[1:])
    else:
        print("Need at least one file path argument!")
