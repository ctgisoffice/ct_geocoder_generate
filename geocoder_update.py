import arcpy
from arcgis.gis import GIS
import arcgis.geometry as GEO
import os
import datetime
from urllib.request import urlopen
from io import BytesIO
from zipfile import ZipFile
from tqdm import tqdm


arcpy.env.overwriteOutput = True


def init():
    global e911_fc,output_dir,e911_dl_url,e911_par_dir,now_str,e911_sub_dir,output_dir,e911_point_locator,centerline_locator
    global parcel_locator,comp_locator,parcels,parcels_exp,parcels_split,centerline,e911_fc,output_dir,int_ws

    #int_ws = 'memory'
    #int_ws = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Geocoder_Pro_Project\Geocoder_Pro_Project_v2026-2.gdb'
    int_ws = r'C:\Users\bergmannc\Documents\Geocoder_Working\Test_Intermediate_Data.gdb'
    e911_dl_url = 'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed'
    e911_par_dir = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Input_Data\E911'
    now_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
    e911_sub_dir = os.path.join(e911_par_dir,f'{now_str}_E911')
    output_dir = os.path.join(r'C:\Users\bergmannc\Documents\Geocoder_Working\Output',f'{now_str}_outputs')


    e911_point_locator = os.path.join(output_dir,'E911_Point_Locator')
    centerline_locator = os.path.join(output_dir,'Centerline_Locator')
    parcel_locator = os.path.join(output_dir,'Parcel_Locator')
    comp_locator = os.path.join(output_dir, 'CT_Composite_E911_Parcels_Centerline')

    parcels = 'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0'
    parcels_exp = os.path.join(int_ws,'parcels_exp')
    parcels_split = os.path.join(int_ws,'parcels_split')
    centerline = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Input_Data\Centerline\Centerline_Shapefile_911_output_9_3.gdb\CT911_roads'


def debugInit():
    global e911_fc, output_dir, e911_dl_url, e911_par_dir,now_str,e911_sub_dir ,output_dir ,e911_point_locator ,centerline_locator
    global parcel_locator ,comp_locator,parcels ,parcels_exp,parcels_split,centerline,e911_fc ,output_dir,int_ws

    #int_ws = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Geocoder_Pro_Project\Geocoder_Pro_Project_v2026-2.gdb'
    int_ws = r'C:\Users\bergmannc\Documents\Geocoder_Pro_Project_v2026-2.gdb'
    e911_dl_url = 'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed'
    e911_par_dir = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Input_Data\E911'
    now_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
    e911_sub_dir = os.path.join(e911_par_dir,f'{now_str}_E911')
    output_dir = os.path.join(r'N:\GIS\Addresses\Geocoder\2026 Update V2\Outputs',f'{now_str}_outputs')
    e911_fc = r''
    e911_point_locator = os.path.join(output_dir,'E911_Point_Locator')
    centerline_locator = os.path.join(output_dir,'Centerline_Locator')
    parcel_locator = os.path.join(output_dir,'Parcel_Locator')
    comp_locator = os.path.join(output_dir, 'CT_Composite_E911_Parcels_Centerline')

    parcels = 'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0'
    parcels_exp = os.path.join(int_ws,'parcels_exp')
    parcels_split = os.path.join(int_ws,'parcels_split')
    centerline = r'N:\GIS\Addresses\Geocoder\2026 Update V2\Input_Data\Centerline\Centerline_Shapefile_911_output_9_3.gdb\CT911_roads'


def downloadE911Data():
    global e911_fc
    if not os.path.isdir(e911_sub_dir):
        os.mkdir(e911_sub_dir)
    print('Downloading E911 Data')
    with urlopen(e911_dl_url) as response:
        with ZipFile(BytesIO(response.read())) as zip_file:
            zip_file.extractall(e911_sub_dir)
            e911_gdb = os.path.join(e911_sub_dir,zip_file.namelist()[0])
            with arcpy.EnvManager(workspace=e911_gdb):
                e911_fc = os.path.join(e911_gdb,arcpy.ListFeatureClasses()[0])

    print('E911 Data Download Successful')

    with open(os.path.join(e911_sub_dir,'readme.txt'),'w') as readme:
        now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
        readme.write(f'E911 data downloaded on {now_ts} from {e911_dl_url}')


   

    if not os.path.isdir(output_dir):
        os.mkdir(output_dir)

def generateLocators():
    global e911_fc   
   

    print('Processing Parcels')
    print('\tExporting Parcels Without Null Location')
    arcpy.conversion.ExportFeatures(
        in_features=parcels,
        out_features=parcels_exp,
        where_clause="LOCATION IS NOT NULL",
        use_field_alias_as_name="NOT_USE_ALIAS",
        sort_field=None
    )

    # parcels_exp = r'C:\Users\bergmannc\Documents\Geocoder_Working\Test_Intermediate_Data.gdb\parcels_exp'
    print('Trimming Location Field')
    with arcpy.da.UpdateCursor(parcels_exp,['LOCATION']) as cursor:
        count = 0
        for row in tqdm(cursor,desc='Counting Parcels'):
            count += 1
        cursor.reset()
        for row in tqdm(cursor,desc='Trimming Location Field',total=count):
            row[0] = row[0].strip()
            cursor.updateRow(row)

    print('\tSplitting Parcel Address Into Components')
    arcpy.geocoding.SplitAddressIntoComponents(
        country_code="USA",
        in_address_data=parcels_exp,
        in_address_fields="Location",
        out_address_data=parcels_split,
        in_exceptions=None
    )

    print('\tApplying Filter to Parcels')
    parcels_clean = 'parcels_clean'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_clean, where_clause='AddNum IS NOT NULL AND AddNum <> \'0\' AND AddNum <> \'\'')


    e911_ref_string = f'\'{e911_fc}\' PointAddress'
    print('Creating E911 Point Locator')
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=e911_ref_string,
        field_mapping=['PointAddress.FEATURE_ID CT911_Address_Points.Site_NGUID',
                       'PointAddress.HOUSE_NUMBER CT911_Address_Points.Add_Number',
                       'PointAddress.STREET_PREFIX_DIR CT911_Address_Points.St_PreDir',
                       'PointAddress.STREET_PREFIX_TYPE CT911_Address_Points.St_PreTyp',
                       'PointAddress.STREET_NAME CT911_Address_Points.St_Name',
                       'PointAddress.STREET_SUFFIX_TYPE CT911_Address_Points.St_PosTyp',
                       'PointAddress.STREET_SUFFIX_DIR CT911_Address_Points.St_PosDir',
                       'PointAddress.SUB_ADDRESS_UNIT CT911_Address_Points.Unit',
                       'PointAddress.SUB_ADDRESS_ROOM CT911_Address_Points.Room',
                       'PointAddress.SUBREGION CT911_Address_Points.County',
                       'PointAddress.REGION CT911_Address_Points.State',
                       'PointAddress.COUNTRY CT911_Address_Points.Country'],
        out_locator=e911_point_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields=None,
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )
    print('\tE911 Point Locator Created Successfully')
    
    print('Creating Parcel Locator')
    parcel_ref_str = f"{parcels_clean} Parcel"
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=parcel_ref_str,
        field_mapping=['Parcel.PARCEL_NAME parcels_split.Parcel_ID',
                    'Parcel.HOUSE_NUMBER parcels_split.AddNum',
                    'Parcel.STREET_PREFIX_DIR parcels_split.StPreDir',
                    'Parcel.STREET_PREFIX_TYPE parcels_split.StPreType',
                    'Parcel.STREET_NAME parcels_split.StName',
                    'Parcel.STREET_SUFFIX_TYPE parcels_split.StType',
                    'Parcel.STREET_SUFFIX_DIR parcels_split.StDir',
                    'Parcel.SUB_ADDRESS_UNIT parcels_split.UnitName',
                    'Parcel.SUB_ADDRESS_UNIT_TYPE parcels_split.UnitType',
                    'Parcel.SUB_ADDRESS_LEVEL parcels_split.LevelName',
                    'Parcel.SUB_ADDRESS_LEVEL_TYPE parcels_split.LevelType',
                    'Parcel.SUB_ADDRESS_BUILDING_UNIT parcels_split.BuildingUnit',
                    'Parcel.SUB_ADDRESS_BUILDING_UNIT_TYPE parcels_split.BuildingType',
                    'Parcel.CITY parcels_split.Town_Name',
                    'Parcel.REGION_ABBR parcels_split.Mailing_State',
                    'Parcel.ZONE parcels_split.Zone',
                    'Parcel.POSTAL parcels_split.Property_Zip'],
        out_locator=parcel_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields=None,
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )
    print('\tParcel Locator Created Successfully')
    centerline_ref_str =f'\'{centerline}\' StreetAddress'
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=centerline_ref_str,
        field_mapping=['StreetAddress.HOUSE_NUMBER_FROM_LEFT CT911_roads.FromAddr_L',
                       'StreetAddress.HOUSE_NUMBER_TO_LEFT CT911_roads.ToAddr_L',
                       'StreetAddress.HOUSE_NUMBER_FROM_RIGHT CT911_roads.FromAddr_R',
                       'StreetAddress.HOUSE_NUMBER_TO_RIGHT CT911_roads.ToAddr_R',
                       'StreetAddress.PARITY_LEFT CT911_roads.Parity_L',
                       'StreetAddress.PARITY_RIGHT CT911_roads.Parity_R',
                       'StreetAddress.STREET_PREFIX_DIR CT911_roads.St_PreDir',
                       'StreetAddress.STREET_PREFIX_TYPE CT911_roads.St_PreTyp',
                       'StreetAddress.STREET_NAME CT911_roads.St_Name',
                       'StreetAddress.STREET_SUFFIX_TYPE CT911_roads.St_PosTyp',
                       'StreetAddress.STREET_SUFFIX_DIR CT911_roads.St_PosDir',
                       'StreetAddress.CITY_LEFT CT911_roads.IncMuni_L',
                       'StreetAddress.CITY_RIGHT CT911_roads.IncMuni_R',
                       'StreetAddress.SUBREGION_LEFT CT911_roads.Country_L',
                       'StreetAddress.SUBREGION_RIGHT CT911_roads.Country_R',
                       'StreetAddress.REGION_LEFT CT911_roads.State_L',
                       'StreetAddress.POSTAL_LEFT CT911_roads.PostCode_L',
                       'StreetAddress.POSTAL_RIGHT CT911_roads.PostCode_R'],
        out_locator=centerline_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields=None,
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )
    
    print('\tCenterline Locator Created Successfully')

    print('Creating Composite Locator')
    print('\tConstructing Field Map')

    fm_strings = ['Address "Address or Place" true true false 150 Text 0 0,First,#,',
                'Address2 "Address2" true true false 150 Text 0 0,First,#,',
                'Address3 "Address3" true true false 150 Text 0 0,First,#,',
                'Neighborhood "Neighborhood" true true false 100 Text 0 0,First,#,',
                'City "City" true true false 100 Text 0 0,First,#,',
                'Subregion "County" true true false 100 Text 0 0,First,#,',
                'Region "State" true true false 100 Text 0 0,First,#,',
                'Postal "ZIP" true true false 20 Text 0 0,First,#,',
                'PostalExt "ZIP4" true true false 20 Text 0 0,First,#,',
                'CountryCode "Country" true true false 100 Text 0 0,First,#,']
    
    comp_field_map = ''
    for fm in fm_strings:
        comp_field_map += fm
        src_str = ','.join([f'{l},{l.split(' ')[0]}.loc,0,-1' for l in [e911_point_locator,parcel_locator,centerline_locator]])
        comp_field_map += f'{src_str};'

    locators_str = ';'.join([f'{l} {os.path.basename(l).split('.')[0]}' for l in [e911_point_locator,parcel_locator,centerline_locator]])

    arcpy.geocoding.CreateCompositeAddressLocator(
        in_address_locators=locators_str,
        in_field_map=comp_field_map,
        out_composite_address_locator=comp_locator
        )
    print('\tComposite Locator Created Successfully')


def main():
    
    #debugInit()
    init()
    downloadE911Data()
    generateLocators()

if __name__ == '__main__':
    main()





# r'Address "Address or Place" true true false 150 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Address,0,254;'
# r'Address2 "Address2" true true false 150 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Address2,0,149;'
# r'Address3 "Address3" true true false 150 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Address3,0,149;'
# r'Neighborhood "Neighborhood" true true false 100 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Neighborhood,0,99;'
# r'City "City" true true false 100 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,City,0,99;'
# r'Subregion "County" true true false 100 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Subregion,0,99;'
# r'Region "State" true true false 100 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Region,0,99;'
# r'Postal "ZIP" true true false 20 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,Postal,0,19;'
# r'PostalExt "ZIP4" true true false 20 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,PostalExt,0,19;'
# r'CountryCode "Country" true true false 100 Text 0 0,First,#,N:\GIS\Addresses\Geocoder\Geocoder_2025\CT_911_2025.loc,CountryCode,0,99'
