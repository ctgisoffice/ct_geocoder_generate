# CT GIS Office Composite Geolocator Creation Script

## Table of Contents

1. [Overview](#overview)
2. [Methodology](#methodology)
    - [Participating Datasets](#participating-datasets)
    - [Configuration File](#configuration-file)
    - [Parcel Data Preprocessing](#parcel-data-preprocessing)
    - [Logging and Validation](#logging-and-validation)
    - [Workflow/Pseudocode](#workflow)
    - [Locator Field Mapping](#locator-field-mapping) 
3. [Guidance for Users](#guidance-for-users)
4. [Run Directory Structure](#run-directory-structure)


## Overview
This script generates a composite geolocater (.loc) for the state of Connecticut using three different addressing data sources: E911 Address Points, Statewide CAMA and Parcel Data, and Connecticut Road Centerlines. This script automatically pulls the latest version of each dataset from their respective sources, performs pre processing operations to increase locator validity, creates individual locators for each dataset, and aggregates the three locators into a composite locator.

## Methodology

### Participating Datasets
- [Connecticut CAMA and Parcel Layer](https://ctmaps.maps.arcgis.com/home/item.html?id=82a733423a244c43a9d4bf552954cea9#overview)
- [Connecticut 9-1-1 Address Points](https://data.ct.gov/Public-Safety/Connecticut-9-1-1-Address-Points/m6xx-nb28/about_data)
- Connecticut Road Centerlines 
    - <em>Note: This dataset does not have a publicly available feature service. The version used to create the locator is stored on the State of Connecticut network and is periodically refreshed.</em>

### Parcel Data Preprocessing
The Connecticut CAMA and Parcel Layer undergoes several preprocessing steps to enhance the validity of the output locator.

1. Export the parcel dataset and apply the following query to filter out parcels without the necessary addressing attributes:
    ```SQL
    Location IS NOT NULL OR Location1 IS NOT NULL
    ```
2. 
2. Trim the Location field by removing any leading or trailing whitespaces
3. Run the [Split Address Into Components](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/split-address-into-components.html?tabs=dialog) tool with the Input Address Field set to "Location"
4. Run the [Check Geometry](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/data-management/check-geometry.html?tabs=dialog) Tool
5. Create the field "geo_check" in output feature class from Step 3 and populate it by joining the output check geometry table (Check Geometry Table "FEATURE_ID" = Parcels "ObjectID") and setting geo_check equal to the "PROBLEM" field from the check geometry table
6. Apply the following query to the parcels feature class from Step 5:

    ```SQL
    AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> '' AND ((geo_check <> 'null geometry' And Shape_Area > 1) Or geo_check IS NULL)
    ```
    This query filters out any corrupted geometry that will prevent the Create Locator tool from running and filter out any records where the Address Number is invalid.

### Configuration File


### Logging and Validation

### Workflow/Pseudocode
1. Initialize [Run Directory](#run-directory-structure)
2. Copy the Centerlines dataset to the run directory
3. Download the E911 Point Address dataset to the run directory
4. Preprocess the Parcels dataset
5. Create locators using the 3 input datasets with the appropriate [field mapping](#locator-field-mapping) using the [Create Locator](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/create-locator.html?tabs=dialog)
    - E911 Point Address Locator (E911PointLoc.loc)
    - Parcel Locator (ParcelLoc.loc)
    - Centerlines Locator (CLLoc.loc)

6. Create the composite locator from the 3 locators created in Step 5 using the [Create Composite Address Locator](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/create-composite-address-locator.html?tabs=dialog) tool (CompLoc.loc) with the following fallback order
    1. E911 Point Address Locator
    2. Parcel Locator
    3. Centerlines Locator
7. Validate the parcels that were not added to the locator due to corrupt geometry by geocoding the addresses in the parcel "Location" field using the output composite locator from Step 6. Log each skipped parcel that cannot be matched with the composite locator.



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

#### Parcel Locator Field Mapping

| Locator Field | Input Dataset Field |
|--------|-------|
| PARCEL_NAME | ObjectID | 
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
| REGION_ABBR | Mailing_State | 
| ZONE | Zone | 
| POSTAL | Property_Zip | 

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

    


## Guidance for Users

1. Clone the github repo to a location on your local machine
2. Examine the E911, Parcel, and Centerline data sources in the "init()" function and ensure they are updated with the location of the latest input layers

    **Example:**
    ```python
    def init():
    ###CODE ABOVE OMITTED INTENTIONALLY###

    #parcel service url
    parcels = 'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0'

    #latest centerline gdb location
    centerline_src = r'N:\GIS\Addresses\Datasets\Centerline Roads\Centerline_Shapefile_911_output_ReceivedOn_06232026\Centerline_Shapefile_911_output\Centerline_Shapefile_911_output_9_3.gdb'
    
    #latest e911 address point download url
    e911_dl_url = 'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed'

    ###CODE BELOW OMITTED INTENTIONALLY###

    ```
3. Update the "working_directory" parameter in the "init()" function to an appropriate location (*Note: It is highly suggested to choose a location on your local machine instead of a network location to increase the speed of the script*)

    **Example:**
    ```python
    def init():
        ###CODE ABOVE OMITTED INTENTIONALLY###

        #Update this variable to an appropriate location on your local machine
        working_dir = r'C:\Users\bergmannc\Documents\Geocoder_Working'

        ###CODE BELOW OMITTED INTENTIONALLY###
    ```
4. Once the script has completed it's run, copy the entire run directory created by the script (which includes log files and automated documentation) to the shared drive.

## Run Directory Structure


```mermaid
flowchart TD
    working["Working Directory (working_dir)"/] --> run["Run Directory ([YYYYMMDDHHSS]_Geolocator)"/]
    run --> input[input/]
    run --> output[output/]
    run --> intermediate[(intermediate_data.gdb)]
    run --> runlog[runlog.txt]

    input --> centerlines[Centerlines/]
    input --> e911[E911/]

    e911 --> e911gdb[(CT911_CTData.gdb)]
    e911 --> e911readme[readme.txt]

    centerlines --> clgdb[("user-defined centerline_src .gdb")]
    centerlines --> clreadme[readme.txt]

    output --> clloc[CLLoc.loc]
    output --> parcelloc[ParcelLoc.loc]
    output --> e911loc[E911PointLoc.loc]
    output --> comploc[CTCompLoc.loc]

    intermediate --> parcels_exp[parcels_exp]
    intermediate --> parcels_split[parcels_split]
    intermediate --> parcels_geocheck[parcels_geocheck]

```

