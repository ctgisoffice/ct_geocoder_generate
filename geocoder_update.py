import arcpy
import os
import datetime
from urllib.request import urlopen
from io import BytesIO
from zipfile import ZipFile
from tqdm import tqdm
import shutil


arcpy.env.overwriteOutput = True
init_message = ''

def iprint(val):
    global init_message
    print(val)
    init_message += f'{'\n' if val[0:2] != '\n' else ''}{val}'


def init():
    global e911_fc,output_dir,e911_dl_url,e911_dir,now_str,output_dir,e911_point_locator,centerline_locator, run_dir, now
    global parcel_locator,comp_locator,parcels,parcels_exp,parcels_split,centerline,e911_fc,output_dir,int_ws, parcels_geo_check
    
    now = datetime.datetime.now()
    now_str = now.strftime('%Y%m%d%H%M%S')
    iprint(f'Run Time: {now.strftime('%m-%d-%Y %H:%M:%S')}')
    iprint('------Initializing global variables and run directory-----')
    parcels = 'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0'
    centerline_src = r'N:\GIS\Addresses\Datasets\Centerline Roads\Centerline_Shapefile_911_output_ReceivedOn_06232026\Centerline_Shapefile_911_output\Centerline_Shapefile_911_output_9_3.gdb'
    e911_dl_url = 'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed'

    working_dir = r'C:\Users\bergmannc\Documents\Geocoder_Working'


    run_dir = os.path.join(working_dir,f'{now_str}_Geolocator')
    iprint(f'Creating Run Directory: {run_dir}')
    if not os.path.isdir(run_dir):
        os.mkdir(run_dir)

    output_dir = os.path.join(run_dir,'ouput')
    iprint(f'Creating output Directory: {output_dir}')
    if not os.path.isdir(output_dir):
        os.mkdir(output_dir)

    input_dir = os.path.join(run_dir,'input')
    iprint(f'Creating input Directory: {input_dir}')
    if not os.path.isdir(input_dir):
        os.mkdir(input_dir)

    e911_dir = os.path.join(input_dir,'E911')
    iprint(f'Creating E911 Directory: {e911_dir}')
    if not os.path.isdir(e911_dir):
        os.mkdir(e911_dir)

    cl_dir = os.path.join(input_dir,'Centerlines')
    iprint(f'Creating Centerlines Directory: {e911_dir}')
    if not os.path.isdir(cl_dir):
        os.mkdir(cl_dir)

    iprint(f'Copying Centerline Data from {centerline_src}')
    input_cl_gdb = shutil.copytree(centerline_src,os.path.join(cl_dir,os.path.basename(os.path.normpath(centerline_src))))
    centerline = os.path.join(input_cl_gdb,'CT911_roads')
    with open(os.path.join(cl_dir,'readme.txt'),'w') as readme:
        now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
        readme.write(f'Centerline data copied on {now_ts} from {centerline_src} to this location')

    int_ws = os.path.join(run_dir,'intermediate_data.gdb')
    iprint(f'Creating intermediate geodatabase: {int_ws}')
    if not os.path.isdir(int_ws):
        arcpy.management.CreateFileGDB(run_dir, 'intermediate_data.gdb')

    e911_point_locator = os.path.join(output_dir,'E911PointLoc')
    centerline_locator = os.path.join(output_dir,'CLLoc')
    parcel_locator = os.path.join(output_dir,'ParcelLoc')
    comp_locator = os.path.join(output_dir, 'CTCompLoc')

    
    parcels_exp = os.path.join(int_ws,'parcels_exp')
    parcels_split = os.path.join(int_ws,'parcels_split')
    parcels_geo_check = os.path.join(int_ws,'parcels_geo_check')
    lprint(init_message,log_only=True)
    
def lprint(val,log_only=False):
    if not log_only: print(val)
    with open(os.path.join(run_dir,'runlog.txt'),'a') as log:
        log.write(f'{'\n' if val[0:2] != '\n' else ''}{val}')

def downloadE911Data():
    global e911_fc

    lprint('\n\n-----Downloading E911 Data-----')
    with urlopen(e911_dl_url) as response:
        with ZipFile(BytesIO(response.read())) as zip_file:
            zip_file.extractall(e911_dir)
            e911_gdb = os.path.join(e911_dir,zip_file.namelist()[0])
            with arcpy.EnvManager(workspace=e911_gdb):
                e911_fc = os.path.join(e911_gdb,arcpy.ListFeatureClasses()[0])

    with open(os.path.join(e911_dir,'readme.txt'),'w') as readme:
        now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
        readme.write(f'E911 data downloaded on {now_ts} from {e911_dl_url}')

    lprint('E911 Data Download Successful\n-------------------------------')


def preprocessParcels():
    global parcels_clean, parcels_skipped_geo
    lprint('\n\n-----Preprocessing Parcels-----')

    lprint('Exporting Parcels (Excluding Parcels with Null "Location" Attribute)')
    arcpy.conversion.ExportFeatures(
        in_features=parcels,
        out_features=parcels_exp,
        where_clause="LOCATION IS NOT NULL",
        use_field_alias_as_name="NOT_USE_ALIAS",
        sort_field=None
    )

    lprint('Trimming Location Field')
    with arcpy.da.UpdateCursor(parcels_exp,['LOCATION']) as cursor:
        count = 0
        for row in tqdm(cursor,desc='Counting Parcels'):
            count += 1
        cursor.reset()
        for row in tqdm(cursor,desc='Trimming Location Field',total=count):
            row[0] = row[0].strip()
            cursor.updateRow(row)

    lprint('Splitting Parcel Address Into Components')
    arcpy.geocoding.SplitAddressIntoComponents(
        country_code="USA",
        in_address_data=parcels_exp,
        in_address_fields="Location",
        out_address_data=parcels_split,
        in_exceptions=None
    )

    lprint('Verifying Parcel Geometry Validity')
    arcpy.management.CheckGeometry(
    in_features=parcels_split,
    out_table=parcels_geo_check,
    validation_method="ESRI"
    )

    parcel_geo_lookup = dict()
    with arcpy.da.SearchCursor(parcels_geo_check,['FEATURE_ID','PROBLEM']) as cursor:
        for row in cursor:
            parcel_geo_lookup[row[0]] = row[1]

    geo_query = f'OBJECTID IN ({','.join([str(i) for i in list(parcel_geo_lookup.keys())])})'

    arcpy.management.AddField(
    in_table=parcels_split,
    field_name="geo_check",
    field_type="TEXT",
    field_precision=None,
    field_scale=None,
    field_length=None,
    field_alias="geo_check",
    field_is_nullable="NULLABLE",
    field_is_required="NON_REQUIRED",
    field_domain="")
    bad_geo_count = 0
    with arcpy.da.UpdateCursor(parcels_split,['OBJECTID','geo_check'],geo_query) as cursor:
        for row in cursor:
            row[1] = parcel_geo_lookup[row[0]]
            bad_geo_count += 1
            cursor.updateRow(row)


    lprint('Applying Filter to Parcels.')
    parcels_clean = 'parcels_clean'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_clean, where_clause='AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\' AND ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')


    lprint('Generating Parcel Preprocess Report')
    parcels_skipped_geo = 'parcels_skipped_geo'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_geo, where_clause='NOT ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL) AND AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\'')

    parcels_skipped_missadd = 'parcels_skipped_missadd'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_missadd, where_clause='NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\') AND ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')

    parcels_skipped_both = 'parcels_skipped_both'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_both, where_clause='NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\') AND NOT ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')

    exported_parcel_ct = len([1 for row in arcpy.da.SearchCursor(parcels_exp,['ObjectID'])])
    raw_parcel_ct = len([1 for row in arcpy.da.SearchCursor(parcels,['ObjectID'])])
    parcels_skipped_noloc_ct = raw_parcel_ct - exported_parcel_ct

    
    parcels_skipped_geo_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_geo,['ObjectID'])])
    parcels_skipped_missadd_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_missadd,['ObjectID'])])
    parcels_skipped_missaddandgeo_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_both,['ObjectID'])])
    parcels_skipped_all_ct = parcels_skipped_missadd_ct+parcels_skipped_missaddandgeo_ct+parcels_skipped_geo_ct+parcels_skipped_noloc_ct

    lprint('\n-------PARCEL PREPROCESS REPORT-------')
    lprint(f'{raw_parcel_ct-parcels_skipped_all_ct} out of {raw_parcel_ct} to be added to Locator\n------------------------------------------')
    lprint(f'\t-Parcels with corrupt geometry skipped: {parcels_skipped_geo_ct}')
    lprint(f'\t-Parcels with missing address numbers skipped: {parcels_skipped_missadd_ct}')
    lprint(f'\t-Parcels with missing "Location" attribute skipped: {parcels_skipped_noloc_ct}')
    lprint(f'\t-Parcels with both missing address number and corrupt geometry skipped: {parcels_skipped_missaddandgeo_ct}')
    lprint('\t---------')
    lprint(f'\tTotal Parcels Skipped: {parcels_skipped_all_ct}')

def generateLocators():
    global e911_fc

    # parcels_exp = r'C:\Users\bergmannc\Documents\Geocoder_Working\Test_Intermediate_Data.gdb\parcels_exp'
    # parcels_split = r'C:\Users\bergmannc\Documents\Geocoder_Working\Test_Intermediate_Data.gdb\parcels_split'
    # parcels_geo_check = r'C:\Users\bergmannc\Documents\Geocoder_Working\Test_Intermediate_Data.gdb\parcels_geo_check'
    lprint('\n\n-----Generating Locators-----')
    e911_ref_string = f'\'{e911_fc}\' PointAddress'
    lprint('Creating E911 Point Locator')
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
                       'PointAddress.COUNTRY CT911_Address_Points.Country',
                       'PointAddress.CITY CT911_Address_Points.Inc_Muni',
                       'PointAddress.POSTAL CT911_Address_Points.Post_Code'],
        out_locator=e911_point_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields=None,
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )
    lprint('\tE911 Point Locator Created Successfully')
    
    lprint('Creating Parcel Locator')
    parcel_ref_str = f"{parcels_clean} Parcel"
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=parcel_ref_str,
        field_mapping=['Parcel.PARCEL_NAME parcels_split.ObjectID',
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
    lprint('\tParcel Locator Created Successfully')


    lprint('Creating Centerline Locator')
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
    
    lprint('\tCenterline Locator Created Successfully')

    lprint('Creating Composite Locator')
    lprint('\tConstructing Field Map')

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
        src_str = ','.join([f'{l}.loc,{fm.split(' ')[0]},0,-1' for l in [e911_point_locator,parcel_locator,centerline_locator]])
        comp_field_map += f'{src_str};'

    locators_str = ';'.join([f'{l} {os.path.basename(l).split('.')[0]}' for l in [e911_point_locator,parcel_locator,centerline_locator]])

    lprint('\tGenerating Locator')
    arcpy.geocoding.CreateCompositeAddressLocator(
        in_address_locators=locators_str,
        in_field_map=comp_field_map,
        out_composite_address_locator=comp_locator,
        in_result_ordering="E911PointLoc.PointAddress,ParcelLoc.Parcel,CLLoc.StreetAddress"
        )
    lprint('\tComposite Locator Created Successfully')

    
def validateSkippedParcels():
    lprint('\n\n------Validating Composite Geolocator Against Parcels with Invalid Geometry-----')
    lprint('Exporting Parcels with Corrupt Geometries to Table')
    parcels_skippedgeo_table=os.path.join(int_ws,'parcels_skippedgeo_table')
    parcels_skippedgeo_located = os.path.join(int_ws,'parcels_skippedgeo_located')
    arcpy.conversion.ExportTable(parcels_skipped_geo, parcels_skippedgeo_table)

    lprint('Searching for Composite Locator Matches')
    arcpy.geocoding.GeocodeAddresses(
    in_table=parcels_skippedgeo_table,
    address_locator=comp_locator,
    in_address_fields="'Single Line Input' Location VISIBLE NONE",
    out_feature_class=parcels_skippedgeo_located,
    country=None,
    location_type="ROUTING_LOCATION",
    category=None,
    output_fields="ALL",
    match_narrative="ADD_MATCH_NARRATIVE")

    no_match_skipped_parcels = [row[0] for row in arcpy.da.SearchCursor(parcels_skippedgeo_located,['USER_Location'],'Status = \'U\'')]

    lprint(f'{len(no_match_skipped_parcels)} parcels with invalid geometry could not be matched with the composite locator{': '+str(no_match_skipped_parcels) if len(no_match_skipped_parcels)>0 else ''}')
     

def main():
    init()
    downloadE911Data()
    preprocessParcels()
    generateLocators()
    validateSkippedParcels()
    lprint(f'\n\nLocator Generated. Script Completed Successfully! (Run Time: {(datetime.datetime.now()-now).total_seconds() / 60} minutes)')

if __name__ == '__main__':
    main()

