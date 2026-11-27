# =====================================================================
# Script: Geocoder Generation Automation Pipeline
# Purpose:
#     Provides end‑to‑end automation for downloading, preprocessing,
#     cleaning, validating, and geocoding Connecticut E911 and parcel
#     datasets. Produces point, parcel, centerline, and composite
#     locators, then validates results using external datasets.
# Code Author: Colin Bergmann
# AI Disclosure: 
#     All executable code was written by a human being.
#     Desciptive comments were drafted with Microsoft co-pilot and 
#     reviewed/modified by a human.       
# =====================================================================

import arcpy
import os
import datetime
from urllib.request import urlopen
from io import BytesIO
from zipfile import ZipFile
from tqdm import tqdm
import re
import copy
import config

# Allow output overwriting for repeatability of runs
arcpy.env.overwriteOutput = True


# ---------------------------------------------------------
# Helper: isEmpty
# ---------------------------------------------------------
def isEmpty(val):
    """
    Returns True if a string value is None or contains only whitespace.

    Parameters
    ----------
    val : str or None
        A value from a dataset attribute that may or may not be populated.

    Returns
    -------
    bool
        True if value is empty or None; False otherwise.
    """
    if val is None:
        return True
    elif val.strip() == "":
        return True
    else:
        return False


# ---------------------------------------------------------
# Helper: cleanLocation
# ---------------------------------------------------------
def cleanLocation(loc_val, loc1_val):
    """
    Normalizes and resolves parcel location attributes.
    Handles ranged street numbers (e.g., '100-104 Main St'),
    expands ranges into individual addresses, and selects the
    most authoritative version when two fields disagree.

    Parameters
    ----------
    loc_val : str
        Primary parcel location string.
    loc1_val : str
        Secondary parcel location string.

    Returns
    -------
    list[str]
        One or more cleaned, normalized location strings.
        Multiple values indicate a house‑number range expansion.
    """

    # ---------------------------------------------
    # Internal helper: Expand "100–105 Main St"
    # ---------------------------------------------
    def listSplitAddresses(address_text):
        """
        Converts address ranges into a list of discrete addresses with detection for odd and even numbering schemes.
        If the ends of the range are either both odd or both even, take every other address in range,
        Otherwise, only take the ends of the range

        Example:
            '100-104 Elm St' -> ['100 Elm St', '102 Elm St', '104 Elm St']
            '100-105 Elm St' -> ['100 Elm St','105 Elm St']
        """
        out_list = []
        loc_base = " ".join(address_text.split(" ")[1:])  # street name part
        min_add_num = int(address_text.split(" ")[0].split("-")[0])
        max_add_num = int(address_text.split(" ")[0].split("-")[1])
        full_range = min_add_num % 2 == max_add_num % 2
        if full_range:
            for i in range(min_add_num, max_add_num + 1,2):
                out_list.append(f"{i} {loc_base}")
        else:
            out_list.append(f"{min_add_num} {loc_base}")
            out_list.append(f"{max_add_num} {loc_base}")


        return out_list

    # Gather both possible locations
    loc_vals = [loc_val, loc1_val]
    location_clean = []
    test_all = True

    # Detect ranged addresses (e.g., "100-104")
    multi_add_num = [
        len(l.split(" ")[0].split("-")) == 2
        and all(n.isnumeric() for n in l.split(" ")[0].split("-"))
        for l in loc_vals
    ]

    # ---------------------------------------------------------
    # If either location contains a range, choose the best one
    # ---------------------------------------------------------
    if any(multi_add_num):
        multi_num_locs = [l for i, l in enumerate(loc_vals) if multi_add_num[i]]
        auth_loc = None

        if len(multi_num_locs) == 2:
            # If both fields contain ranged addresses with identical text:
            if multi_num_locs[0].upper() == multi_num_locs[1].upper():
                auth_loc = multi_num_locs[0]
            else:
                # Otherwise choose the wider numeric range
                diffs = [
                    int(l.split(" ")[0].split("-")[1]) -
                    int(l.split(" ")[0].split("-")[0])
                    for l in loc_vals
                ]

                if abs(diffs[0]) - abs(diffs[1]) == 0:
                    # If both ranges are equal, pairwise compare expansions
                    loc_lists = [listSplitAddresses(l) for l in loc_vals]
                    loc_set = list(zip(loc_lists[0], loc_lists[1]))
                else:
                    auth_loc = loc_vals[diffs.index(max(diffs))]

        elif len(multi_num_locs) == 1:
            # Only one location contains a range → authoritative
            auth_loc = multi_num_locs[0]

        # Expand range into list of discrete addresses
        if auth_loc is not None:
            test_all = False
            location_clean = listSplitAddresses(auth_loc)

    else:
        # No ranges to resolve → evaluate the pair as-is
        loc_set = [(loc_val, loc1_val)]

    # ---------------------------------------------------------
    # If test_all, apply fallback tie‑breaking rules
    # ---------------------------------------------------------
    if test_all:
        for locs in loc_set:
            loc, loc1 = locs
            first_is_num = loc.split(" ")[0].isnumeric()
            second_is_num = loc1.split(" ")[0].isnumeric()

            if first_is_num and not second_is_num:
                location_clean.append(loc)
            elif second_is_num and not first_is_num:
                location_clean.append(loc1)
            elif loc.upper() == loc1.upper() or len(loc) > len(loc1):
                location_clean.append(loc)
            elif len(loc1) > len(loc):
                location_clean.append(loc1)
            #if all other fallback conditions are not met, fall back to first input location
            else:
                location_clean.append(loc)

    # Standardize suffix “LA” → “LANE”
    location_clean = [re.sub(r" LA$", " LANE", l) for l in location_clean]

    return location_clean

# ---------------------------------------------------------
# downloadE911Data
# ---------------------------------------------------------
def downloadE911Data(gc):
    """
    Downloads the E911 address point dataset ZIP file, extracts it into the
    working directory, identifies the feature class inside the geodatabase,
    and triggers preprocessing of the dataset.

    Parameters
    ----------
    gc : GeocoderOutput
        Configuration object containing directory paths, URLs, and logging
        helpers produced by config.GeocoderOutput().
    """
    gc.lprint("\n\n-----Downloading and Processing E911 Data-----")

    # Download the ZIP file and extract its contents directly from memory
    with urlopen(gc.e911_dl_url) as response:
        with ZipFile(BytesIO(response.read())) as zip_file:
            zip_file.extractall(gc.e911_dir)

            # Identify the extracted file geodatabase and its first feature class
            e911_gdb = os.path.join(gc.e911_dir, zip_file.namelist()[0])
            with arcpy.EnvManager(workspace=e911_gdb):
                e911_fc_exp = os.path.join(e911_gdb, arcpy.ListFeatureClasses()[0])

    # Record when the dataset was downloaded for traceability
    with open(os.path.join(gc.e911_dir, "readme.txt"), "w") as readme:
        now_ts = datetime.datetime.now().strftime("%m-%d-%Y")
        readme.write(f"E911 data downloaded on {now_ts} from {gc.e911_dl_url}")

    # Process the downloaded file
    preprocessE911Data(e911_fc_exp, gc)

    gc.lprint("E911 Data Downloaded and Processed Successfully")
    gc.lprint("\n------------------------------------------------")


# ---------------------------------------------------------
# preprocessE911Data
# ---------------------------------------------------------
def preprocessE911Data(e911_points, gc):
    """
    Performs a spatial join between E911 address points and Census block
    polygons to attach the appropriate FIPS block identifier. Only the
    FIPS field is retained from Census Blocks to keep output clean.

    Parameters
    ----------
    e911_points : str (path)
        Feature class containing the downloaded E911 address points.
    gc : GeocoderOutput
        Configuration object containing paths to Census data and workspace.
    """
    gc.lprint("\n\tAdding FIPS Code to E911 Data")

    # ---------------------------------------------
    # Internal helper: createFieldMap
    # ---------------------------------------------
    def createFieldMap(e911, blocks):
        """
        Builds a field mapping so that only the FIPS (GEOID) field from the
        Census Blocks is transferred into the joined output.

        This reduces clutter and ensures the E911 dataset receives exactly
        one additional enriched field.
        """
        block_fields = [f.name for f in arcpy.ListFields(blocks)]
        field_mappings = arcpy.FieldMappings()

        field_mappings.addTable(e911)
        field_mappings.addTable(blocks)

        fips_field = "GEOID"

        # Iterate through all potential fields and selectively retain only FIPS
        for fm in field_mappings.fields:
            if fm.name in block_fields:
                field_idx = field_mappings.findFieldMapIndex(fm.name)

                if fm.name != fips_field:
                    # Remove everything except GEOID
                    field_mappings.removeFieldMap(field_idx)
                else:
                    # Rename GEOID -> FIPS for consistency with downstream code
                    fm_out = field_mappings.getFieldMap(field_idx)
                    fm_out_field = fm_out.outputField
                    fm_out_field.name = "FIPS"
                    fm_out_field.aliasName = "FIPS"
                    fm_out.outputField = fm_out_field
                    field_mappings.replaceFieldMap(field_idx, fm_out)

        return field_mappings

    # Build final field mapping for spatial join
    fms = createFieldMap(e911_points, gc.census_blocks)

    # Spatial join: assigns each address point the Census block it falls within
    arcpy.analysis.SpatialJoin(
        target_features=e911_points,
        join_features=gc.census_blocks,
        out_feature_class=gc.e911_fc,
        join_operation="JOIN_ONE_TO_ONE",
        join_type="KEEP_ALL",
        field_mapping=fms,
        match_option="INTERSECT"
    )

    gc.lprint("\n\tFIPS Code Added to E911 Data Successfully\n")

# ---------------------------------------------------------
# preprocessParcels
# ---------------------------------------------------------
def preprocessParcels(gc):
    """
    Cleans and standardizes parcel address attributes, expands ranged
    addresses (e.g., 100–104 Main St), validates parcel geometry,
    identifies and reports skipped parcels, and prepares a cleaned
    feature layer used for parcel-based locator creation.

    Parameters
    ----------
    gc : GeocoderOutput
        Configuration object containing all parcel paths and output dirs.

    Returns
    -------
    arcpy.FeatureLayer
        Feature layer containing cleaned and validated parcel features
        suitable for locator creation.
    """

    gc.lprint("\n\n-------------------Preprocessing Parcels-------------------")
    gc.lprint("\nExporting Parcels (Excluding Parcels with Null \"Location\" Attribute)")

    # Export only parcels with at least one populated location field
    arcpy.conversion.ExportFeatures(
        in_features=gc.parcels,
        out_features=gc.parcels_exp,
        where_clause="Location IS NOT NULL OR Location_1 IS NOT NULL",
        use_field_alias_as_name="NOT_USE_ALIAS"
    )

    # Construct full working field list for update cursor
    parcel_fields = (
        ["Location", "Location_1"] +
        [f.name for f in arcpy.ListFields(gc.parcels_exp)
         if f.name not in ["Location", "Location_1", "Parcel_ID"]] +
        ["SHAPE@", "Parcel_ID"]
    )

    new_rows = []
    split_parcel_ct = 0  # count parcels whose address expanded to multiple rows

    # -----------------------------------------------------
    # First pass: count rows for tqdm progress bar
    # Second pass: clean & expand address ranges
    # -----------------------------------------------------
    with arcpy.da.UpdateCursor(gc.parcels_exp, parcel_fields) as cursor:
        count = 0
        for row in tqdm(cursor, desc="Counting Parcels"):
            count += 1
        cursor.reset()

        for row in tqdm(cursor, desc="Processing Location Field", total=count):

            # Trim extra whitespace in location strings
            location = " ".join(row[0].split()) if not isEmpty(row[0]) else ""
            location_1 = " ".join(row[1].split()) if not isEmpty(row[1]) else ""

            # Determin authorative (most complete) location string and expand ranged addresses if needed
            clean_locations = cleanLocation(location, location_1)

            if len(clean_locations) > 1:
                split_parcel_ct += 1  # track range expansions

            # First house number in split addresses overwrites original row; others become new rows
            for i, l in enumerate(clean_locations):
                if i == 0:
                    row[0] = l
                else:
                    copy_row = copy.deepcopy(row)
                    copy_row[0] = l
                    copy_row[-1] = "_COPIED_"
                    new_rows.append(copy_row)

            cursor.updateRow(row)

    # Insert newly created rows representing additional address numbers
    with arcpy.da.InsertCursor(gc.parcels_exp, parcel_fields) as cursor:
        for nr in tqdm(new_rows,
                       desc="Adding Copied Parcels from Multi-Number Addresses",
                       total=len(new_rows)):
            cursor.insertRow(nr)

    gc.lprint("Splitting Parcel Address Into Components")

    # Parse address components (street name, number, unit, etc.)
    arcpy.geocoding.SplitAddressIntoComponents(
        country_code="USA",
        in_address_data=gc.parcels_exp,
        in_address_fields="Location",
        out_address_data=gc.parcels_split
    )

    gc.lprint("Verifying Parcel Geometry Validity")

    # Identify geometry errors (null geometry, self‑intersections, etc.)
    arcpy.management.CheckGeometry(
        in_features=gc.parcels_split,
        out_table=gc.parcels_geo_check,
        validation_method="ESRI"
    )

    parcel_geo_lookup = {}

    # Build lookup of OBJECTID -> geometry problem text
    with arcpy.da.SearchCursor(gc.parcels_geo_check, ["FEATURE_ID", "PROBLEM"]) as cursor:
        for row in cursor:
            parcel_geo_lookup[row[0]] = row[1]

    # Build SQL filter for parcels with geometry issues
    geo_query = f"OBJECTID IN ({','.join([str(i) for i in parcel_geo_lookup.keys()])})"

    # Add field to store geometry issues
    arcpy.management.AddField(
        in_table=gc.parcels_split,
        field_name="geo_check",
        field_type="TEXT",
        field_alias="geo_check"
    )

    bad_geo_count = 0

    # Populate geo_check for problem parcels
    with arcpy.da.UpdateCursor(gc.parcels_split, ["OBJECTID", "geo_check"], geo_query) as cursor:
        for row in cursor:
            row[1] = parcel_geo_lookup[row[0]]
            bad_geo_count += 1
            cursor.updateRow(row)

    # ---------------------------------------------------------
    # Build layers representing skipped‑parcel categories
    # ---------------------------------------------------------

    gc.lprint("Generating Parcel Preprocess Report")

    parcels_skipped_geo = arcpy.management.MakeFeatureLayer(
        gc.parcels_split, 'parcels_skipped_geo',
        where_clause=(
            "(Parcel_ID <> '_COPIED_' OR Parcel_ID IS NULL) AND "
            "NOT ((geo_check <> 'null geometry' AND Shape_Area > 1) OR geo_check IS NULL) AND "
            "AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> ''"
        )
    )

    parcels_skipped_missadd = "parcels_skipped_missadd"
    arcpy.management.MakeFeatureLayer(
        gc.parcels_split, parcels_skipped_missadd,
        where_clause=(
            "(Parcel_ID <> '_COPIED_' OR Parcel_ID IS NULL) AND "
            "NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> '') AND "
            "((geo_check <> 'null geometry' AND Shape_Area > 1) OR geo_check IS NULL)"
        )
    )

    parcels_skipped_both = "parcels_skipped_both"
    arcpy.management.MakeFeatureLayer(
        gc.parcels_split, parcels_skipped_both,
        where_clause=(
            "(Parcel_ID <> '_COPIED_' OR Parcel_ID IS NULL) AND "
            "NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> '') AND "
            "NOT ((geo_check <> 'null geometry' AND Shape_Area > 1) OR geo_check IS NULL)"
        )
    )

    # ---------------------------------------------------------
    # Compute summary counts for reporting
    # ---------------------------------------------------------
    exported_parcel_ct = len([1 for _ in arcpy.da.SearchCursor(gc.parcels_exp, ["ObjectID"])])
    raw_parcel_ct = len([1 for _ in arcpy.da.SearchCursor(gc.parcels, ["ObjectID"])])

    parcels_skipped_noloc_ct = raw_parcel_ct - (exported_parcel_ct - len(new_rows))
    parcels_skipped_geo_ct = len([1 for _ in arcpy.da.SearchCursor(parcels_skipped_geo, ["ObjectID"])])
    parcels_skipped_missadd_ct = len([1 for _ in arcpy.da.SearchCursor(parcels_skipped_missadd, ["ObjectID"])])
    parcels_skipped_missaddandgeo_ct = len([1 for _ in arcpy.da.SearchCursor(parcels_skipped_both, ["ObjectID"])])

    parcels_skipped_all_ct = (
        parcels_skipped_geo_ct +
        parcels_skipped_missadd_ct +
        parcels_skipped_missaddandgeo_ct +
        parcels_skipped_noloc_ct
    )

    # ---------------------------------------------------------
    # Print summary report
    # ---------------------------------------------------------
    gc.lprint("\n==============PARCEL PREPROCESS REPORT==============")
    gc.lprint(f"{raw_parcel_ct - parcels_skipped_all_ct} out of {raw_parcel_ct} to be added to Locator")
    gc.lprint("\n====================================================")

    gc.lprint(f"\n-Parcels with corrupt geometry skipped: {parcels_skipped_geo_ct}")
    gc.lprint(f"-Parcels with missing address numbers skipped: {parcels_skipped_missadd_ct}")
    gc.lprint(f"-Parcels with missing \"Location\" attribute skipped: {parcels_skipped_noloc_ct}")
    gc.lprint(f"-Parcels with both missing address number and corrupt geometry skipped: {parcels_skipped_missaddandgeo_ct}")

    gc.lprint("\n----------------------------------------------------\n")
    gc.lprint(f"Total Parcels Skipped: {parcels_skipped_all_ct}")

    gc.lprint("\n--------Parcel Ranged Address Duplications---------")
    gc.lprint(f"\n-Parcels with ranged house numbers split: {split_parcel_ct}")
    gc.lprint(f"-Additional duplicate parcels added from split ranges house numbers: {len(new_rows)}")
    gc.lprint("---------------------------------------------------")
    gc.lprint("=======================================================")

    # ---------------------------------------------------------
    # Generate "cleaned" parcel layer for locator creation
    # ---------------------------------------------------------
    parcels_clean = arcpy.management.MakeFeatureLayer(
        gc.parcels_split, "parcels_clean",
        where_clause=(
            "AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> '' AND "
            "((geo_check <> 'null geometry' AND Shape_Area > 1) OR geo_check IS NULL)"
        )
    )

    gc.lprint("\nAdding and Populating State & State Code Field to Cleaned Parcel Data")
    gc.lprint("-------------------------------------------------------------")

    # Add state code fields required for locator reference dataset
    arcpy.management.AddField(
        in_table=parcels_clean,
        field_name="STATE_CODE",
        field_type="TEXT",
        field_length=5
    )

    arcpy.management.AddField(
        in_table=parcels_clean,
        field_name="STATE",
        field_type="TEXT",
        field_length=20
    )

    with arcpy.da.UpdateCursor(parcels_clean, ["STATE_CODE", "STATE"]) as cursor:
        for row in cursor:
            row[0] = "CT"
            row[1] = "Connecticut"
            cursor.updateRow(row)

    return parcels_clean, parcels_skipped_geo

# ---------------------------------------------------------
# generateLocators
# ---------------------------------------------------------
def generateLocators(gc, parcels_clean):
    """
    Creates all required geocoding locators:
      - E911 point address locator
      - Parcel address locator
      - Street centerline locator
      - Composite locator combining all three

    The function uses ArcGIS's CreateLocator and
    CreateCompositeAddressLocator tools, mapping input fields
    from CT datasets into standard geocoding roles.

    Parameters
    ----------
    gc : GeocoderOutput
        Configuration object containing paths, output directories,
        and names for each locator type.
    parcels_clean : arcpy.FeatureLayer
        Cleaned parcels with valid geometry and populated address fields.
    """
    gc.lprint("\n\n-----------Generating Locators----------")

    # Build reference string for E911 point address source
    e911_ref_string = f"'{gc.e911_fc}' PointAddress"

    gc.lprint("\nCreating E911 Point Locator")

    # ---------------------------------------------------------
    # E911 POINT LOCATOR
    # ---------------------------------------------------------
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=e911_ref_string,

        # Field mappings define how CT911 fields map to standard locator roles
        field_mapping=[
            "PointAddress.FEATURE_ID CT911_Address_Points_w_FIPS.Site_NGUID",
            "PointAddress.HOUSE_NUMBER CT911_Address_Points_w_FIPS.Add_Number",
            "PointAddress.STREET_PREFIX_DIR CT911_Address_Points_w_FIPS.St_PreDir",
            "PointAddress.STREET_PREFIX_TYPE CT911_Address_Points_w_FIPS.St_PreTyp",
            "PointAddress.STREET_NAME CT911_Address_Points_w_FIPS.St_Name",
            "PointAddress.STREET_SUFFIX_TYPE CT911_Address_Points_w_FIPS.St_PosTyp",
            "PointAddress.STREET_SUFFIX_DIR CT911_Address_Points_w_FIPS.St_PosDir",
            "PointAddress.SUB_ADDRESS_UNIT CT911_Address_Points_w_FIPS.Unit",
            "PointAddress.SUB_ADDRESS_ROOM CT911_Address_Points_w_FIPS.Room",
            "PointAddress.SUBREGION CT911_Address_Points_w_FIPS.County",
            "PointAddress.REGION CT911_Address_Points_w_FIPS.State",
            "PointAddress.COUNTRY CT911_Address_Points_w_FIPS.Country",
            "PointAddress.CITY CT911_Address_Points_w_FIPS.Inc_Muni",
            "PointAddress.POSTAL CT911_Address_Points_w_FIPS.Post_Code",
            "PointAddress.FIPS_BLOCK_LVL CT911_Address_Points_w_FIPS.FIPS"
        ],

        out_locator=gc.e911_point_locator,
        language_code="ENG",
        custom_output_fields="FIPS_BLOCK_LVL",
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )

    gc.lprint("\tE911 Point Locator Created Successfully")

    # ---------------------------------------------------------
    # PARCEL LOCATOR
    # ---------------------------------------------------------
    gc.lprint("Creating Parcel Locator")

    parcel_ref_str = f"{parcels_clean} PointAddress"

    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=parcel_ref_str,

        # Mapping fields extracted from SplitAddressIntoComponents
        field_mapping=[
            "PointAddress.HOUSE_NUMBER parcels_split.AddNum",
            "PointAddress.STREET_PREFIX_DIR parcels_split.StPreDir",
            "PointAddress.STREET_PREFIX_TYPE parcels_split.StPreType",
            "PointAddress.STREET_NAME parcels_split.StName",
            "PointAddress.STREET_SUFFIX_TYPE parcels_split.StType",
            "PointAddress.STREET_SUFFIX_DIR parcels_split.StDir",
            "PointAddress.SUB_ADDRESS_UNIT parcels_split.UnitName",
            "PointAddress.SUB_ADDRESS_UNIT_TYPE parcels_split.UnitType",
            "PointAddress.SUB_ADDRESS_LEVEL parcels_split.LevelName",
            "PointAddress.SUB_ADDRESS_LEVEL_TYPE parcels_split.LevelType",
            "PointAddress.SUB_ADDRESS_BUILDING_UNIT parcels_split.BuildingUnit",
            "PointAddress.SUB_ADDRESS_BUILDING_UNIT_TYPE parcels_split.BuildingType",
            "PointAddress.CITY parcels_split.Town_Name",
            "PointAddress.REGION parcels_split.STATE",
            "PointAddress.REGION_ABBR parcels_split.STATE_CODE",
            "PointAddress.ZONE parcels_split.Zone",
            "PointAddress.POSTAL parcels_split.ZIP_CODE",
            "PointAddress.FIPS_TRACT_LVL parcels_split.FIPS",
            "PointAddress.ZONE parcels_split.Zone"
        ],

        out_locator=gc.parcel_locator,
        language_code="ENG",
        custom_output_fields="FIPS_TRACT_LVL",
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )

    gc.lprint("\tParcel Locator Created Successfully")

    # ---------------------------------------------------------
    # CENTERLINE LOCATOR
    # ---------------------------------------------------------
    gc.lprint("Creating Centerline Locator")

    centerline_ref_str = f"'{gc.centerline}' StreetAddress"

    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=centerline_ref_str,

        # Field mapping describes left + right address ranges
        field_mapping=[
            "StreetAddress.HOUSE_NUMBER_FROM_LEFT CT911_roads.FromAddr_L",
            "StreetAddress.HOUSE_NUMBER_TO_LEFT CT911_roads.ToAddr_L",
            "StreetAddress.HOUSE_NUMBER_FROM_RIGHT CT911_roads.FromAddr_R",
            "StreetAddress.HOUSE_NUMBER_TO_RIGHT CT911_roads.ToAddr_R",
            "StreetAddress.PARITY_LEFT CT911_roads.Parity_L",
            "StreetAddress.PARITY_RIGHT CT911_roads.Parity_R",
            "StreetAddress.STREET_PREFIX_DIR CT911_roads.St_PreDir",
            "StreetAddress.STREET_PREFIX_TYPE CT911_roads.St_PreTyp",
            "StreetAddress.STREET_NAME CT911_roads.St_Name",
            "StreetAddress.STREET_SUFFIX_TYPE CT911_roads.St_PosTyp",
            "StreetAddress.STREET_SUFFIX_DIR CT911_roads.St_PosDir",
            "StreetAddress.CITY_LEFT CT911_roads.IncMuni_L",
            "StreetAddress.CITY_RIGHT CT911_roads.IncMuni_R",
            "StreetAddress.SUBREGION_LEFT CT911_roads.Country_L",
            "StreetAddress.SUBREGION_RIGHT CT911_roads.Country_R",
            "StreetAddress.REGION_LEFT CT911_roads.State_L",
            "StreetAddress.POSTAL_LEFT CT911_roads.PostCode_L",
            "StreetAddress.POSTAL_RIGHT CT911_roads.PostCode_R"
        ],

        out_locator=gc.centerline_locator,
        language_code="ENG",
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )

    gc.lprint("\tCenterline Locator Created Successfully")

    # ---------------------------------------------------------
    # COMPOSITE LOCATOR
    # ---------------------------------------------------------
    gc.lprint("Creating Composite Locator")
    gc.lprint("\tConstructing Field Map")

    # These strings define the standardized input address fields
    fm_strings = [
        'Address "Address or Place" true true false 150 Text 0 0,First,#,',
        'Address2 "Address2" true true false 150 Text 0 0,First,#,',
        'Address3 "Address3" true true false 150 Text 0 0,First,#,',
        'Neighborhood "Neighborhood" true true false 100 Text 0 0,First,#,',
        'City "City" true true false 100 Text 0 0,First,#,',
        'Subregion "County" true true false 100 Text 0 0,First,#,',
        'Region "State" true true false 100 Text 0 0,First,#,',
        'Postal "ZIP" true true false 20 Text 0 0,First,#,',
        'PostalExt "ZIP4" true true false 20 Text 0 0,First,#,',
        'CountryCode "Country" true true false 100 Text 0 0,First,#,'
    ]

    comp_field_map = ""

    # Create combined field mapping for all three locators
    for fm in fm_strings:
        comp_field_map += fm

        # Add each individual locator as a source
        src_str = ",".join(
            f"{loc}.loc,{fm.split(' ')[0]},0,-1"
            for loc in [
                gc.e911_point_locator,
                gc.parcel_locator,
                gc.centerline_locator
            ]
        )

        comp_field_map += f"{src_str};"

    # Build locator source list string
    locators_str = ";".join(
        f"{loc}.loc {os.path.basename(loc).split('.')[0]}"
        for loc in [
            gc.e911_point_locator,
            gc.parcel_locator,
            gc.centerline_locator
        ]
    )

    gc.lprint("\tGenerating Locator")

    arcpy.geocoding.CreateCompositeAddressLocator(
        in_address_locators=locators_str,
        in_field_map=comp_field_map,
        out_composite_address_locator=gc.comp_locator,

        # Order of preference when multiple locators match
        in_result_ordering=(
            "E911PointLoc.PointAddress,"
            "ParcelLoc.PointAddress,"
            "CLLoc.StreetAddress"
        )
    )

    gc.lprint("\tComposite Locator Created Successfully")
    gc.lprint("------------------------------------------")

# ---------------------------------------------------------
# validateSkippedParcels
# ---------------------------------------------------------
def validateSkippedParcels(gc,parcels_skipped_geo):
    """
    Geocodes parcels that were skipped due to invalid geometry using the
    composite locator. This helps determine whether such parcels could
    still be successfully matched even though they were excluded from the
    parcel-based reference dataset.

    Parameters
    ----------
    gc : GeocoderOutput
        Configuration object containing paths and outputs for validation.
    """
    gc.lprint("\n\n-----------Validating Composite Geolocator Against Parcels with Invalid Geometry-----------")

    gc.lprint("\nExporting Parcels with Corrupt Geometries to Table")

    parcels_skippedgeo_table = os.path.join(gc.parcel_ws, "parcels_skippedgeo_table")
    parcels_skippedgeo_located = os.path.join(gc.parcel_ws, "parcels_skippedgeo_located")

    # Export problematic parcels to a standalone table
    arcpy.conversion.ExportTable(parcels_skipped_geo, parcels_skippedgeo_table)

    gc.lprint("Searching for Composite Locator Matches")

    # Attempt geocoding using the composite locator
    arcpy.geocoding.GeocodeAddresses(
        in_table=parcels_skippedgeo_table,
        address_locator=gc.comp_locator,
        in_address_fields="'Single Line Input' Location VISIBLE NONE",
        out_feature_class=parcels_skippedgeo_located,
        location_type="ROUTING_LOCATION",
        output_fields="ALL",
        match_narrative="ADD_MATCH_NARRATIVE"
    )

    # Check which parcels remain unmatched
    no_match_skipped_parcels = [
        row[0]
        for row in arcpy.da.SearchCursor(
            parcels_skippedgeo_located,
            ["USER_Location"],
            "Status = 'U'"
        )
    ]

    gc.lprint(
        f"{len(no_match_skipped_parcels)} parcels with invalid geometry could not be matched with the composite locator"
        + (": " + str(no_match_skipped_parcels) if len(no_match_skipped_parcels) > 0 else "")
    )

    gc.lprint("---------------------------------------------------------------------------------------------")


# ---------------------------------------------------------
# validateLocator
# ---------------------------------------------------------
def validateLocators(gc):
    """
    Validates all output locators using an external dataset
    (CT Child Care and Youth Camp Licensing Program). Produces:

      - Match status breakdown (Matched / Unmatched / Tied)
      - Locator usage distribution (For composite geolocator only)
      - Average match score

    Parameters
    ----------
    gc : GeocoderOutput
        Contains directories and paths used for validation processing.
    """
    gc.lprint("\n\n-------------Validating Output Locators---------------")

    val_input_dl_url = (
        "https://data.ct.gov/api/v3/views/h8mr-dn95/export.csv"
        "?cacheBust=1791188153&accessType=DOWNLOAD"
    )

    val_input = os.path.join(gc.val_dir, "ChildCareAndYouthCampLicensingProgramData.csv")

    gc.lprint(f"\n-Downloading Validation Data from {val_input_dl_url}...")

    # Download validation CSV
    with urlopen(val_input_dl_url) as response, open(val_input, "wb") as file:
        file.write(response.read())

    gc.lprint("\tValidation data downloaded successfully.")

    # Write metadata record
    with open(os.path.join(gc.val_dir, "readme.txt"), "w") as readme:
        now_ts = datetime.datetime.now().strftime("%m-%d-%Y")
        readme.write(f"{val_input} data downloaded on {now_ts} from {val_input_dl_url}")

    gc.lprint("-Geocoding Addresses")
    locators = [{'name':'CTCompLoc','locator':gc.comp_locator,'children':["E911PointLoc", "CLLoc", "ParcelLoc"]},
                {'name':'E911PointLoc','locator':gc.e911_point_locator,'children':None},
                {'name':'ParcelLoc','locator':gc.parcel_locator,'children':None},
                {'name':'CLLoc','locator':gc.centerline_locator,'children':None}]
    for this_loc in locators:
        val_geocoded = os.path.join(gc.val_ws, f"ValidationData_geocoded_{this_loc['name']}")

        # Geocode using composite locator with standard US address roles
        arcpy.geocoding.GeocodeAddresses(
            in_table=val_input,
            address_locator=this_loc['locator'],
            in_address_fields=(
                "'Address or Place' Address2 VISIBLE NONE;"
                "Address2 <None> VISIBLE NONE;"
                "Address3 <None> VISIBLE NONE;"
                "Neighborhood <None> VISIBLE NONE;"
                "City City VISIBLE NONE;"
                "County <None> VISIBLE NONE;"
                "State StateCode VISIBLE NONE;"
                "ZIP ZipCode VISIBLE NONE;"
                "ZIP4 <None> VISIBLE NONE;"
                "Country <None> VISIBLE NONE"
            ),
            out_feature_class=val_geocoded,
            out_relationship_type="STATIC",
            location_type="ADDRESS_LOCATION",
            output_fields="ALL",
            match_narrative="ADD_MATCH_NARRATIVE"
        )

        gc.lprint("-Reading Geocoded Results")

        status_vals = []
        scores = []
        locs = []

        # Map locator codes to human-readable labels
        c_dict = {"M": "Matched", "U": "Unmatched", "T": "Tied"}
        loc_fields = ["Status", "Score"]
        if this_loc['children'] is not None: loc_fields.append('Loc_name')
        with arcpy.da.SearchCursor(val_geocoded,loc_fields) as cursor:
            for row in cursor:
                status_vals.append(row[0])
                scores.append(row[1])
                if this_loc['children'] is not None: locs.append(row[2])

        # ---------------------------------------------------------
        # Validation Report
        # ---------------------------------------------------------
        gc.lprint(f"\n\n===============Validation Report ({this_loc['name']})=================")
        gc.lprint(f"\nTotal Input Addresses: {len(status_vals)}")

        gc.lprint("\nMatch Statuses:")
        for code, desc in c_dict.items():
            count = status_vals.count(code)
            perc = round(count / len(status_vals) * 100, 2)
            gc.lprint(f"\t-{desc}: {count} ({perc}%)")

        if this_loc['children'] is not None:
            gc.lprint("\nLocators Used for Matched and Tied Results:")
            tot_matched_locs = len(locs) - status_vals.count("U")

            for l in this_loc['children']:
                l_count = locs.count(l)
                l_perc = round(l_count / tot_matched_locs * 100, 2)
                gc.lprint(f"\t-{l}: {l_count} ({l_perc}%)")

        gc.lprint(f"Average Match Score (Excluding Unmatched Addresses): {round(sum(scores) / (len(scores)-scores.count(0)), 2)}")
        gc.lprint("\n==================================================")
        gc.lprint("\n----------------------------------------------------------------")


# ---------------------------------------------------------
# main
# ---------------------------------------------------------
def main():
    """
    Primary workflow controller for the entire geocoding pipeline.
    Prompts user for working directory, initializes configuration,
    downloads E911 data, preprocesses parcels, generates locators,
    validates skipped parcels, and runs final locator validation.
    """
    start_dt = datetime.datetime.now()
    valid_dir = False

    # Prompt repeatedly until a valid working directory is supplied
    while not valid_dir:
        working_directory = input("Enter your working directory: ")
        if os.path.isdir(working_directory):
            valid_dir = True
        else:
            print("Working Directory is not valid. Enter a valid working directory.")

    # Initialize geocoder configuration (directories, logger, paths)
    gc = config.GeocoderOutput(working_dir=working_directory)
    gc.createDirectories()
    gc.lprint(gc.init_message, log_only=True)

    # Execute workflow steps
    downloadE911Data(gc)
    processed_parcels, parcels_skipped_geo = preprocessParcels(gc)
    generateLocators(gc, processed_parcels)
    validateSkippedParcels(gc,parcels_skipped_geo)
    validateLocators(gc)

    gc.lprint(
        f"\n\nLocator Generated. Script Completed Successfully! "
        f"(Run Time: {(datetime.datetime.now() - start_dt).total_seconds() / 60} minutes)"
    )


if __name__ == "__main__":
    main()