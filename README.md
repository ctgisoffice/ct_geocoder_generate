# CT GIS Office Composite Geolocator Creation Script

## Table of Contents

1. [Overview](#overview)
1. [Configuration File](#configuration-file)
1. [Participating Datasets](#participating-datasets)
1. [Methodology](#methodology)
    - [Parcel Data Preprocessing](#parcel-data-preprocessing)
    - [E911 Data Preprocessing](#e911-data-preprocessing)
    - [Workflow/Pseudocode](#workflow)
    - [Locator Field Mapping](#locator-field-mapping) 
    - [Logging and Validation](#logging-and-validation)
1. [Guidance for Users](#guidance-for-users)
1. [Run Directory Structure](#run-directory-structure)


## Overview
This script generates a composite geolocater (.loc) for the state of Connecticut using three different addressing data sources: E911 Address Points, Statewide CAMA and Parcel Data, and Connecticut Road Centerlines. This script automatically pulls the latest version of each dataset from their respective sources, performs pre processing operations to increase locator validity, creates individual locators for each dataset,aggregates the three locators into a composite locator, and validates both the composite locator and individual locators.

## Configuration File

The configuration file (config.py) defines the URLs and file paths of the participating data sources and the output and intermediate file locations relative the to user selected run directory location. It also contains a method called createDirectories that initializes the [run directory](#run-directory-structure). The configuration files defaults are outlined in this document (See [Participating Datasets](#participating-datasets) and [Run Directory](#run-directory-structure)), but can be updated if needed

## Participating Datasets
### Locator Data Sources
- [Connecticut CAMA and Parcel Layer](https://ctmaps.maps.arcgis.com/home/item.html?id=82a733423a244c43a9d4bf552954cea9#overview)
- [Connecticut 9-1-1 Address Points](https://data.ct.gov/Public-Safety/Connecticut-9-1-1-Address-Points/m6xx-nb28/about_data)
- Connecticut Road Centerlines 
    - <em>Note: This dataset does not have a publicly available feature service. The version used to create the locator is stored on the State of Connecticut network and is periodically refreshed.</em>

### Reference Data Sources
- [ESRI Living Atlas Census Blocks Layer](https://www.arcgis.com/home/item.html?id=d795eaa6ee7a40bdb2efeb2d001bf823#overview)

### Validation Data Sources

- [CT Child Care and Youth Camp Licensing Program](https://data.ct.gov/Business/Child-Care-Youth-Camp-Licensing-Program-Data/h8mr-dn95/about_data)


## Methodology

### Parcel Data Preprocessing
The Connecticut CAMA and Parcel Layer undergoes several preprocessing steps to enhance the validity of the output locator.



1. Export the parcel dataset and apply the following query to filter out parcels without the necessary addressing attributes:

    ```SQL
    Location IS NOT NULL OR Location1 IS NOT NULL
    ```
2. Clean and process the parcel location fields (which contain the parcel street address) to determine the authoritative location.

    
    <div style="background-color: #eceff1;border-left:5px solid #75a0f0;border-radius:5px;padding:10px">

    <div style="font-size:20px;color: #75a0f0;display:flex;align-items:center">
    
    <img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxZW0iIGhlaWdodD0iMWVtIiB2aWV3Qm94PSIwIDAgMzIgMzIiPgoJPHBhdGggZD0iTTAgMGgzMnYzMkgweiIgZmlsbD0ibm9uZSIgLz4KCTxwYXRoIGZpbGw9IiM3NWEwZjAiIGQ9Ik0xNyAyMnYtOGgtNHYyaDJ2NmgtM3YyaDh2LTJ6TTE2IDhhMS41IDEuNSAwIDEgMCAxLjUgMS41QTEuNSAxLjUgMCAwIDAgMTYgOCIgLz4KCTxwYXRoIGZpbGw9IiM3NWEwZjAiIGQ9Ik0xNiAzMGExNCAxNCAwIDEgMSAxNC0xNGExNCAxNCAwIDAgMS0xNCAxNG0wLTI2YTEyIDEyIDAgMSAwIDEyIDEyQTEyIDEyIDAgMCAwIDE2IDQiIC8+Cjwvc3ZnPgo=" height="25"> <b> &nbsp;Note
    </b>
    <br>
    
    </div>
    
    The parcel dataset contains two fields that potentially contain the parcel address: Location and Location1. In most cases, these fields either contain the same value or one is populated while the other is Null. However, there are some instances where both fields are populated with different values and the script must determine which value to use. 

    </div>
    
    <br>

    * Clean both location fields (Location and Location1) by removing any leading, trailing, or intermediate whitespaces.

        | Input Value | Output Value |
        |--------|-------|
        | "&nbsp;&nbsp;123 Main Street" | "123 Main Street" | 
        | "456 Second Street&nbsp;&nbsp;" | "456 Second Street" |
        | "&nbsp;&nbsp;18 &nbsp;&nbsp;&nbsp; Broadway&nbsp;&nbsp;Boulevard&nbsp;&nbsp;" | "18 Brodway Boulevard" |

    * Determine which address field &mdash; Location or Location1 &mdash; has the most complete address using the following fallback rules (in order), and assign it as the <b>authoritative location</b>:

        1. If only one location field is populated, use the populated field as the authoritative location. 

            | Location | Location1 | Authoritative Location | 
            |--------|-------| -------- |
            | 123 Main Street | <em>Null</em> | 123 Main Street |
            | <em>Null</em> | 456 Second Street | 456 Second Street |
            | 123 Main Street | 456 Second Street | <b>Go to next rule<b> |

        1. Check if either location field has ranged address numbers (e.g., 100-103). Use the field with a larger address number range as the authoritative location. If both location fields have different ranges of the same size, [parse the ranged addresses](#address-parsing)  from each location field and pairwise compare (denoted below with "::" ) each set using the subsequent fallback rules for each pair.

            | Location | Location1 | Authoritative Location | 
            |--------|-------| -------- |
            | 1-3 Main Street | 1 Main Street | 1-3 Main Street |
            | 3 Main Street | 1-3 Main Street |  1-3 Main Street |
            | 1-5 Main Street | 1-3 Main Street | 1-5 Main Street |
            | 1-3 Main Street | 2-4 Main Street | <b>Pairwise compare the following address sets using the subsequent rules:</b><br>1 Main Street :: 2 Main Street<br>3 Main Street :: 4 Main Street |
            | 123 Main Street | 456 Second Street | <b>Go to next rule</b> |

        1. If only one location field starts with an number, use that field as the authoritative location.

            | Location | Location1 | Authoritative Location | 
            |--------|-------| -------- |
            | 123 Main Street | Main Street | 123 Main Street |
            | Main Street | 123 Main Street |  123 Main Street |
            | 123 Main Street | Main Street, 123 | 123 Main Street |
            | 123 Main Street | 456 Second Street | <b>Go to next rule</b>|

        1. Use the location field with more characters as the authoritative field.

            | Location | Location1 | Authoritative Location | 
            |--------|-------| -------- |
            | 123 Main Street | 12 Main Street | 123 Main Street |
            | 123 Main Street Unit 3 | 123 Main Street |  123 Main St Unit 3 |
            | 123 Main St | 123 Main Street N | 123 Main Street N |
            | 123 Main Street | 456 Second Street | 456 Second Street|
            | 123 Main Street | 456 Main Street | <b>Go to next rule</b>|
        
        1. If none of the previous fallback rules are able to identify an authoritative location value, use the Location field as the authoritative location.

            | Location | Location1 | Authoritative Location | 
            |--------|-------| -------- |
            | 123 Main Street | 456 Main Street | 456 Main Street |

1. If the authoratative location is a ranged address (e.g., 1-3 Main St), parse the address range into discrete parcels, each with one address in the range. For example, if a parcel has an authoritative location of 1-3 Main St, reassign that parcel's address to 1 Main St, duplicate the parcel, and assign the duplicated parcel the address of 3 Main St.

    ```mermaid
    ---
    title: Ranged Address Parsing Example
    config:
        layout: elk
    ---

    flowchart LR
        main["<b>Original Parcel</b><br>1-5 Main St"] --> 1["<b>Original Parcel</b><br>1 Main St"]
        main --> 2["<b>Duplicate of Original Parcel</b><br>3 Main St"]
        main --> 3["<b>Duplicate of Original Parcel</b><br>5 Main St"]
    ```

    <b><a id="address-parsing"></a>Address range parsing:</b>
    * If the minimum and maxiumum number in the address range are either both odd or both even numbers, it is assumed that the range only consists of odd or even numbers, respectively.
    * If either the minimum or maxium numbers in the address range are even and the other is odd, only use the minimum and maximum address numbers for the parsed addresses.

        | Input Ranged Address | Output Parsed Addresses | 
        |--------|-------| 
        | 1-5 Main St | 1 Main St<br>3 Main St<br>5 Main St |
        | 2-6 Main St | 2 Main St<br>4 Main St<br>6 Main St |
        | 1-6 Main St | 1 Main St<br>6 Main St |
    
1. Run the [Split Address Into Components](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/split-address-into-components.html?tabs=dialog) tool with the Input Address Field set to the authoritative location.
1. Run the [Check Geometry](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/data-management/check-geometry.html?tabs=dialog) Tool
1. Create the field "geo_check" in output feature class from Step 4 and populate it by joining the output check geometry table (Check Geometry Table "FEATURE_ID" = Parcels "ObjectID") and setting geo_check equal to the "PROBLEM" field from the check geometry table
1. Apply the following query to the parcels feature class from Step 5:

    ```SQL
    AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> '' AND ((geo_check <> 'null geometry' And Shape_Area > 1) Or geo_check IS NULL)
    ```
    This query filters out any corrupted geometry that will prevent the Create Locator tool from running and removes any records where the Address Number is invalid.


### E911 Data Preprocessing

Once the E911 data is downloaded, the FIPS block codes are added to each address point from the [ESRI Living Atlas Census Blocks Layer](https://www.arcgis.com/home/item.html?id=d795eaa6ee7a40bdb2efeb2d001bf823#overview) using the following workflow:

1. Create a field mappings object that includes all of the fields from the E911 dataset and <b>only</b> the FIPS Code field (GEOID) from the census block dataset
1. Run the [Spatial Join Tool](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/analysis/spatial-join.html?tabs=dialog) to add the block level FIPS codes to the E911 dataset.

    | Parameter | Value | 
    |--------|-------| 
    | Target Features | E911 Address Points |
    | Join Features | Census Blocks |
    | Output Feature Class | CT911_Address_Points_w_FIPS |
    | Join Operation | One to One |
    | Join Type | Keep All |
    | Field Mapping | Field mappings object created in Step 1 |
    | Match Option | Intersect |


### Workflow/Pseudocode
1. Initialize [Run Directory](#run-directory-structure)
1. Copy the Centerlines dataset to the run directory
1. Download the E911 Point Address dataset to the run directory
1. Preprocess the E911 Point Address dataset
1. Preprocess the Parcels dataset
1. Log the total number of parcels with valid street addresses and geometries that are able to be added to the parcel locator.
1. Create locators using the 3 input datasets with the appropriate [field mapping](#locator-field-mapping) using the [Create Locator](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/create-locator.html?tabs=dialog)
    - E911 Point Address Locator (E911PointLoc.loc)
    - Parcel Locator (ParcelLoc.loc)
    - Centerlines Locator (CLLoc.loc)

1. Create the composite locator from the 3 locators created in Step 5 using the [Create Composite Address Locator](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/create-composite-address-locator.html?tabs=dialog) tool (CompLoc.loc) with the following fallback order

    | Fallback Order | Locator | Locator Name | Locator Type
    | --- | --- | --- | --- | 
    | 1 | E911 Point Address Locator | E911PointLoc.loc | Point Address |
    | 2 | Parcel Locator | ParcelLoc.loc | Point Address | 
    | 3 | Centerlines Locator | CLLoc.loc | Street Address | 

1. Validate the parcels that were not added to the locator due to corrupt geometry by geocoding the addresses in the parcel "Location" field using the output composite locator from Step 6. Log each skipped parcel that cannot be matched with the composite locator.
1. Validate all individual locators and the composite locator using a test dataset


### Locator Field Mapping

#### E911 Point Address Locator Field Mapping

| Locator Field | Input Dataset Field |
|--------|-------|
| FEATURE_ID | Site_NGUID | 
| HOUSE_NUMBER | Add_Number | 
| STREET_PREFIX_DIR | St_PreDir | 
| STREET_PREFIX_TYPE | St_PreTyp | 
| STREET_NAME | St_Name | 
| STREET_SUFFIX_TYPE | St_PosTyp | 
| STREET_SUFFIX_DIR | St_PosDir | 
| SUB_ADDRESS_UNIT | Unit | 
| SUB_ADDRESS_ROOM | Room | 
| SUBREGION | County | 
| REGION | State | 
| COUNTRY | Country | 
| CITY | Inc_Muni | 
| POSTAL | Post_Code |
| FIPS_BLOCK_LVL | FIPS |

#### Parcel Locator Field Mapping

| Locator Field | Input Dataset Field |
|--------|-------|
| HOUSE_NUMBER | AddNum |
| STREET_PREFIX_DIR | StPreDir |
| STREET_PREFIX_TYPE | StPreType |
| STREET_NAME | StName |
| STREET_SUFFIX_TYPE | StType |
| STREET_SUFFIX_DIR | StDir |
| SUB_ADDRESS_UNIT | UnitName |
| SUB_ADDRESS_UNIT_TYPE | UnitType |
| SUB_ADDRESS_LEVEL | LevelName |
| SUB_ADDRESS_LEVEL_TYPE | LevelType |
| SUB_ADDRESS_BUILDING_UNIT | BuildingUnit |
| SUB_ADDRESS_BUILDING_UNIT_TYPE | BuildingType |
| CITY | Town_Name |
| REGION | STATE |
| REGION_ABBR | STATE_CODE |
| ZONE | Zone |
| POSTAL | ZIP_CODE |
| FIPS_TRACT_LVL | FIPS |
| ZONE | Zone |
 

#### Centerline Locator Field Mapping

| Locator Field | Input Dataset Field |
|--------|-------|
| HOUSE_NUMBER_FROM_LEFT | FromAddr_L | 
| HOUSE_NUMBER_TO_LEFT | ToAddr_L | 
| HOUSE_NUMBER_FROM_RIGHT | FromAddr_R | 
| HOUSE_NUMBER_TO_RIGHT | ToAddr_R | 
| PARITY_LEFT | Parity_L | 
| PARITY_RIGHT | Parity_R | 
| STREET_PREFIX_DIR | St_PreDir | 
| STREET_PREFIX_TYPE | St_PreTyp | 
| STREET_NAME | St_Name | 
| STREET_SUFFIX_TYPE | St_PosTyp | 
| STREET_SUFFIX_DIR | St_PosDir | 
| CITY_LEFT | IncMuni_L | 
| CITY_RIGHT | IncMuni_R | 
| SUBREGION_LEFT | Country_L | 
| SUBREGION_RIGHT | Country_R | 
| REGION_LEFT | State_L | 
| POSTAL_LEFT | PostCode_L | 
| POSTAL_RIGHT | PostCode_R | 

### Logging and Validation

#### Run Log
The geocoder creation script generates a comprehensive run log (See [Run Directory Structure](#run-directory-structure)) that includes the following a print out of the processes performed by the script as well as validation and preprocessing reports.

#### Data Source Log
The geocoder creation script generates a readme file the for [participating dataset](#participating-datasets) that is copied/downloaded. The readme includes the location from which each dataset was copied and the date and time that it was copied.

#### Parcel Preprocessing Validation & Report
During [parcel preprocessing](#parcel-data-preprocessing), parcels with invalid geometries are omitted from the parcel locator. To determine the extent to which these ommitted parcels affect the output geocoding results, any valid address that is skipped due to corrupt geometry of the associated parcel is geocoded with the output composite locator. The number of these address that could not be matched with the composite locator (i.e., do not have any matches in either the E911 or Centerline locators) are reported in the run log.

Additionally the following metrics resulting parcel preprocessing are reported in the run log:
- The number of parcels added to the locator versus the total number of parcels in the source data
    - The number of parcels omitted due to corrupt geometry
    - The number of parcels omitted due to missing address numbers (e.g., Address = "Main St")
    - The number of parcels omitted due to missing street addresses (i.e., both Location and Location1 are null)
    - The number of parcels omitted due to <b>both</b> missing address numbers and corrupt geometries
    - The total number of parcels omitted
- The number of parcels with ranged addresses that we parsed into discrete parcels
- The number of additional parcels added from the ranged address parsing

#### Locator Validation & Report
Once all locators are created, a test dataset (see [Participating Datasets](#participating-datasets)) is geocoded with each one to confirm it's validity and catch any issues. For each validation run, the following information is reported from the resultant geocoded dataset:

- Total Input Addresses<br>
    - <b>Example:</b> 16,274
- Distributribution of Match Statuses

    - <b>Example:</b>
        | Match Status | Total Count | Percentage |
        |--- | --- | --- |
        | Matched | 16,076 | 97.78% |
        | Unmatched | 148 | 0.91% |
        | Tied | 50 | 0.31% |
- Distribution of Locators Used for Matched and Tied Results (<b>Composite Locator Only</b>):

    - <b>Example:</b>
        | Locator | Count  | Percentage |
        |--- | --- | --- |
        | E911 Point Locator | 14,246 | 88.34% |
        | Centerline Locator | 1,385 | 8.59% |
        | Parcel Locator | 495 | 3.07% |

- Average Match Score (Excluding Unmatched Addresses)
    - <b>Example:</b> 98.71%



## Guidance for Users

1. Clone the github repo to a location on your local machine
2. Examine the E911, Parcel, and Centerline data sources in the [configuration file](#configuration-file) and ensure they are updated with the location of the latest input layers

3. Run the script geocoder_generate.py script and, when prompted, enter the location you want the script to create the [run directory](#run-directory-structure)
4. Once the script has completed it's run, copy the entire run directory created by the script (which includes log files and automated documentation) to the shared drive.

## Run Directory Structure


<pre class="mermaid">
---
config:
    layout: elk
---
flowchart LR
    working["User-Selected Directory"/] --> run["Run Directory ([YYYYMMDDHHSS]_Geolocator)"/]
    run --> input[source_data/]
    run --> output[output_geolocators/]
    run --> validation[geolocator_validation/]
    run --> runlog[runlog.txt]

    input --> centerlines[Centerlines/]
    input --> e911[E911/]
    input --> parcels[Parcel_CAMA/]

    parcels --> parcel_exp_ws[(Parcel_CAMA_export.gdb/)]
    parcels --> parcel_ws[(Parcel_CAMA_preprocessing.gdb/)]

    parcel_exp_ws --> parcels_exp[parcels_exp]

    parcel_ws --> parcels_split[parcels_split]
    parcel_ws --> parcels_geocheck[parcels_geocheck]

    e911 --> e911gdb[(CT911_CTData.gdb)]
    e911 --> e911ws[(E911_preprocessing.gdb)]
    e911 --> e911readme[readme.txt]

    e911gdb --> e911exp[CT911_Address_Points]
    e911ws --> e911wFIPS[CT911_Address_Points_w_FIPS]

    centerlines --> clgdb[(Centerline_Shapefile_911_output_9_3.gdb)]
    centerlines --> clreadme[readme.txt]

    clgdb --> clexp[CT911_roads]

    output --> clloc[CLLoc.loc]
    output --> parcelloc[ParcelLoc.loc]
    output --> e911loc[E911PointLoc.loc]
    output --> comploc[CTCompLoc.loc]

    validation --> testcsv[ChildCareAndYoutCampLicensingProgramData.csv]
    validation --> valreadme[readme.txt]
    validation --> valws[(validation_workspace.gdb)]

    valws --> valCLLoc[ValidationData_geocoded_CLLoc]
    valws --> valE911Loc[ValidationData_geocoded_E911PointLoc]
    valws --> valParcelLoc[ValidationData_geocoded_ParcelLoc]
    valws --> valCompLoc[ValidationData_geocoded_CTCompLoc]
</pre>



<script type="module">
  import mermaid from 'https://jsdelivr.net';
  mermaid.initialize({ startOnLoad: true });
</script>






