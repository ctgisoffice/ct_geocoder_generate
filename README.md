# CT GIS Office Composite Geolocator Creation Script

## Table of Contents

1. [Overview](#overview)
2. [Methodology](#methodology)
    - [Participating Datasets](#participating-datasets)
    - [Parcel Data Preprocessing](#parcel-data-preprocessing)
    - [Workflow](#workflow) 
3. [Instructions](#instructions)


## Overview
This script generates a composite geolocater (.loc) for the state of Connecticut using three different addressing data sources

## Methodology

### Participating Datasets
- [Connecticut CAMA and Parcel Layer](https://ctmaps.maps.arcgis.com/home/item.html?id=82a733423a244c43a9d4bf552954cea9#overview)
- [Connecticut 9-1-1 Address Points](https://data.ct.gov/Public-Safety/Connecticut-9-1-1-Address-Points/m6xx-nb28/about_data)
- Connecticut Road Centerlines 

### Parcel Data Preprocessing
The parcel datasets must be preprocessed in order to be used as a source for the ArcGIS [Create Locator](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/create-locator.html?tabs=dialog) tool

1. Export the parcel dataset and apply the following query to filter out parcels without the necessary addressing attributes:
    ```SQL
    Location IS NOT NULL
    ```
2. Trim the Location field by removing any leading or trailing whitespaces
3. Run the [Split Address Into Components](https://doc.esri.com/en/arcgis-pro/latest/tool-reference/geocoding/split-address-into-components.html?tabs=dialog)

### Workflow

## Instructions

## Run Directory Structure
