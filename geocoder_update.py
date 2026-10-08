import arcpy
import os
import datetime
from urllib.request import urlopen
from io import BytesIO
from zipfile import ZipFile
from tqdm import tqdm
import shutil
import re
import copy

arcpy.env.overwriteOutput = True
init_message = ''

def isEmpty(val):
    if val is None:
        return True
    elif val.strip() == '':
        return True
    else:
        return False

def iprint(val):
    global init_message
    print(val)
    init_message += f'{'\n' if val[0:2] != '\n' else ''}{val}'

def cleanLocation(loc_val,loc1_val):

    def listSplitAddresses(address_text):
        out_list = list()
        loc_base = ' '.join(address_text.split(' ')[1:])
        min_add_num = int(address_text.split(' ')[0].split('-')[0])
        max_add_num = int(address_text.split(' ')[0].split('-')[1])
        for i in range(min_add_num,max_add_num + 1):
            out_list.append(f'{str(i)} {loc_base}')

        return out_list

    loc_vals = [loc_val,loc1_val]
    location_clean = []
    test_all = False
    multi_add_num = [len(l.split(' ')[0].split('-'))==2 and all([n.isnumeric() for n in l.split(' ')[0].split('-')]) for l in loc_vals]
    if any(multi_add_num):
        multi_num_locs = [l for i, l in enumerate(loc_vals) if multi_add_num[i]]
        auth_loc = None
        if len(multi_num_locs) == 2:
            if multi_num_locs[0].upper() ==  multi_num_locs[1].upper():
                auth_loc =  multi_num_locs[0]
            else:
                add_num_diffs = [int(l.split(' ')[0].split('-')[1])-int(l.split(' ')[0].split('-')[0]) for l in loc_vals]
                if abs(add_num_diffs[0]) - abs(add_num_diffs[1]) == 0:
                    loc_lists = []
                    for l in loc_vals:
                        loc_lists.append(listSplitAddresses(l))
                    loc_set = list(zip(loc_lists[0],loc_lists[1]))

                else:
                    auth_loc = loc_vals[add_num_diffs.index(max(add_num_diffs))]
        elif len(multi_num_locs) == 1:
            auth_loc = multi_num_locs[0]  
        else:
            test_all = False

        if auth_loc is not None:
            test_all = False
            location_clean = listSplitAddresses(auth_loc)

    else:
        loc_set = [(loc_val,loc1_val)]
    if test_all:
        for locs in loc_set:
            loc = locs[0]
            loc1 = locs[1]
            if loc.split(' ')[0].isnumeric() and not loc1.split(' ')[0].isnumeric():
                location_clean.append(loc)
            elif not loc.split(' ')[0].isnumeric() and loc1.split(' ')[0].isnumeric():
                location_clean.append(loc1)
            elif loc.upper() == loc1.upper() or len(loc) > len(loc1):
                location_clean.append(loc)
            elif len(loc1) > len(loc):
                location_clean.append(loc1)
            else:
                location_clean.append('')

    location_clean = [re.sub(r' LA$',' LANE',l) for l in location_clean]
    
    return location_clean
  
def init():
    global e911_fc,output_dir,e911_dl_url,e911_dir,now_str,output_dir,e911_point_locator,centerline_locator, run_dir, now, val_dir, val_ws
    global parcel_locator,comp_locator,parcels,parcels_exp,parcels_split,centerline,e911_fc,output_dir,int_ws, parcels_geo_check, census_blocks, parcels_clean_point
    
    now = datetime.datetime.now()
    now_str = now.strftime('%Y%m%d%H%M%S')
    iprint(f'Run Time: {now.strftime('%m-%d-%Y %H:%M:%S')}')
    iprint('--------------------Initializing global variables and run directory--------------------')
    parcels = 'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0'
    centerline_src = r'N:\GIS\Addresses\Datasets\Centerline Roads\Centerline_Shapefile_911_output_ReceivedOn_06232026\Centerline_Shapefile_911_output\Centerline_Shapefile_911_output_9_3.gdb'
    e911_dl_url = 'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed'
    census_blocks = 'https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/US_Census_Blocks_v1/FeatureServer/0'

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

    val_dir = os.path.join(run_dir,'validation')
    iprint(f'Creating validation Directory: {val_dir}')
    if not os.path.isdir(val_dir):
        os.mkdir(val_dir)

    val_ws = os.path.join(val_dir,'validation_workspace.gdb')
    iprint(f'Creating validation geodatabase: {val_ws}')
    if not os.path.isdir(val_ws):
        arcpy.management.CreateFileGDB(val_dir,'validation_workspace.gdb')

    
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

    iprint('---------------------------------------------------------------------------------------')
    e911_point_locator = os.path.join(output_dir,'E911PointLoc')
    centerline_locator = os.path.join(output_dir,'CLLoc')
    parcel_locator = os.path.join(output_dir,'ParcelLoc')
    comp_locator = os.path.join(output_dir, 'CTCompLoc')

    
    parcels_exp = os.path.join(int_ws,'parcels_exp')
    parcels_split = os.path.join(int_ws,'parcels_split')
    parcels_geo_check = os.path.join(int_ws,'parcels_geo_check')
    parcels_clean_point = os.path.join(int_ws,'parcels_clean_point')
    lprint(init_message,log_only=True)
    
    
def lprint(val,log_only=False):
    if not log_only: print(val)
    with open(os.path.join(run_dir,'runlog.txt'),'a') as log:
        log.write(f'{'\n' if val[0:2] != '\n' else ''}{val}')

def downloadE911Data():
    global e911_fc_exp

    lprint('\n\n-----Downloading and Processing E911 Data-----')
    with urlopen(e911_dl_url) as response:
        with ZipFile(BytesIO(response.read())) as zip_file:
            zip_file.extractall(e911_dir)
            e911_gdb = os.path.join(e911_dir,zip_file.namelist()[0])
            with arcpy.EnvManager(workspace=e911_gdb):
                e911_fc_exp = os.path.join(e911_gdb,arcpy.ListFeatureClasses()[0])

    with open(os.path.join(e911_dir,'readme.txt'),'w') as readme:
        now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
        readme.write(f'E911 data downloaded on {now_ts} from {e911_dl_url}')

    preprocessE911Data(e911_fc_exp)

    lprint('E911 Data Downloaded and Processed Successfully')
    lprint('\n------------------------------------------------')

def preprocessE911Data(e911_points):
    lprint('\n\tAdding FIPS Code to E911 Data')
    global census_blocks, e911_fc
    def createFieldMap(e911,blocks):
        block_fields = [f.name for f in arcpy.ListFields(blocks)]
        field_mappings = arcpy.FieldMappings() #initialize field mappings
        field_mappings.addTable(e911) #add input table
        field_mappings.addTable(blocks)
        fips_field = 'GEOID'

        for fm in field_mappings.fields:
            if fm.name in block_fields:
                field_idx = field_mappings.findFieldMapIndex(fm.name)
                if fm.name != fips_field:
                    field_mappings.removeFieldMap(field_idx)
                else:
                    fm_out = field_mappings.getFieldMap(field_idx)
                    fm_out_field = fm_out.outputField
                    fm_out_field.name = 'FIPS'
                    fm_out_field.aliasName = 'FIPS'
                    fm_out.outputField = fm_out_field
                    field_mappings.replaceFieldMap(field_idx,fm_out)

        return field_mappings

    fms = createFieldMap(e911_points,census_blocks)
    e911_fc = os.path.join(int_ws,'CT911_Address_Points_w_FIPS')
    arcpy.analysis.SpatialJoin(
        target_features=e911_points,
        join_features=census_blocks,
        out_feature_class=e911_fc,
        join_operation="JOIN_ONE_TO_ONE",
        join_type="KEEP_ALL",
        field_mapping=fms,
        match_option="INTERSECT"
    )
    lprint('\n\tFIPS Code Added to E911 Data Successfully\n')

def preprocessParcels():
    global parcels_clean, parcels_skipped_geo, parcels_clean_point
    lprint('\n\n-------------------Preprocessing Parcels-------------------')
    
    lprint('\nExporting Parcels (Excluding Parcels with Null "Location" Attribute)')
    arcpy.conversion.ExportFeatures(
        in_features=parcels,
        out_features=parcels_exp,
        where_clause="Location IS NOT NULL OR Location_1 IS NOT NULL",
        use_field_alias_as_name="NOT_USE_ALIAS",
        sort_field=None
    )

    parcel_fields = ['Location','Location_1'] + [f.name for f in arcpy.ListFields(parcels_exp) if f.name not in ['Location','Location_1','Parcel_ID']] + ['SHAPE@','Parcel_ID']
    new_rows = []
    split_parcel_ct = 0
    with arcpy.da.UpdateCursor(parcels_exp,parcel_fields) as cursor:
        count = 0
        for row in tqdm(cursor,desc='Counting Parcels'):
            count += 1
        cursor.reset()
        for row in tqdm(cursor,desc='Processing Location Field',total=count):
            location = ' '.join(row[0].split()) if not isEmpty(row[0]) else ''
            location_1 = ' '.join(row[1].split()) if not isEmpty(row[1]) else ''

            clean_locations = cleanLocation(location,location_1)
            if len(clean_locations) > 1: split_parcel_ct += 1
            for i, l in enumerate(clean_locations):
                if i == 0:
                    row[0] = l
                else:
                    copy_row = copy.deepcopy(row)
                    copy_row[0] = l
                    copy_row[-1] = '_COPIED_'
                    new_rows.append(copy_row)

            cursor.updateRow(row)


    with arcpy.da.InsertCursor(parcels_exp,parcel_fields) as cursor:
        for nr in tqdm(new_rows,desc='Adding Copied Parcels from Multi-Number Addresses',total=len(new_rows)):
            cursor.insertRow(nr)



    lprint('Splitting Parcel Address Into Components')
    arcpy.geocoding.SplitAddressIntoComponents(
        country_code="USA",
        in_address_data=parcels_exp,
        in_address_fields="Location",
        out_address_data=parcels_split,
        in_exceptions=None
    )

    # parcels_split = r'C:\Users\bergmannc\Documents\Geocoder_Working\20260915123604_Geolocator\intermediate_data.gdb\parcels_split'
    # parcels_exp = r'C:\Users\bergmannc\Documents\Geocoder_Working\20260915123604_Geolocator\intermediate_data.gdb\parcels_exp'

    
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
    parcels_clean_report = 'parcels_clean_report'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_clean_report, where_clause='(Parcel_ID <> \'_COPIED_\' OR Parcel_ID IS NULL) AND AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\' AND ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')


    lprint('Generating Parcel Preprocess Report')
    parcels_skipped_geo = 'parcels_skipped_geo'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_geo, where_clause='(Parcel_ID <> \'_COPIED_\' OR Parcel_ID IS NULL) AND NOT ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL) AND AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\'')

    parcels_skipped_missadd = 'parcels_skipped_missadd'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_missadd, where_clause='(Parcel_ID <> \'_COPIED_\' OR Parcel_ID IS NULL) AND NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\') AND ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')

    parcels_skipped_both = 'parcels_skipped_both'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_skipped_both, where_clause='(Parcel_ID <> \'_COPIED_\' OR Parcel_ID IS NULL) AND NOT (AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\') AND NOT ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')

    exported_parcel_ct = len([1 for row in arcpy.da.SearchCursor(parcels_exp,['ObjectID'])])
    raw_parcel_ct = len([1 for row in arcpy.da.SearchCursor(parcels,['ObjectID'])])
    parcels_skipped_noloc_ct = raw_parcel_ct - (exported_parcel_ct - len(new_rows))

    
    parcels_skipped_geo_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_geo,['ObjectID'])])
    parcels_skipped_missadd_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_missadd,['ObjectID'])])
    parcels_skipped_missaddandgeo_ct = len([1 for row in arcpy.da.SearchCursor(parcels_skipped_both,['ObjectID'])])
    parcels_skipped_all_ct = parcels_skipped_missadd_ct+parcels_skipped_missaddandgeo_ct+parcels_skipped_geo_ct+parcels_skipped_noloc_ct

    lprint('\n==============PARCEL PREPROCESS REPORT==============')
    lprint(f'{raw_parcel_ct-parcels_skipped_all_ct} out of {raw_parcel_ct} to be added to Locator')
    lprint('\n====================================================')
    lprint(f'\n-Parcels with corrupt geometry skipped: {parcels_skipped_geo_ct}')
    lprint(f'-Parcels with missing address numbers skipped: {parcels_skipped_missadd_ct}')
    lprint(f'-Parcels with missing "Location" attribute skipped: {parcels_skipped_noloc_ct}')
    lprint(f'-Parcels with both missing address number and corrupt geometry skipped: {parcels_skipped_missaddandgeo_ct}')
    lprint('\n----------------------------------------------------\n')
    lprint(f'Total Parcels Skipped: {parcels_skipped_all_ct}')
    lprint('\n--------Parcel Ranged Address Duplications---------')
    lprint(f'\n-Parcels with ranged house numbers split: {split_parcel_ct}')
    lprint(f'-Additional duplicate parcels added from split ranges house numbers: {len(new_rows)}')
    lprint('---------------------------------------------------')
    lprint('=======================================================')
    parcels_clean = 'parcels_clean'
    arcpy.management.MakeFeatureLayer(parcels_split, parcels_clean, where_clause='AddNum IS NOT NULL AND CAST(AddNum AS INT) <> 0 AND AddNum <> \'\' AND ((geo_check <> \'null geometry\' And Shape_Area > 1) Or geo_check IS NULL)')

    lprint('\nAdding and Populating State & State Code Field to Cleaned Parcel Data')
    lprint('-------------------------------------------------------------')
    arcpy.management.AddField(
        in_table=parcels_clean,
        field_name="STATE_CODE",
        field_type="TEXT",
        field_precision=None,
        field_scale=None,
        field_length=5,
        field_alias="State Code",
        field_is_nullable="NULLABLE",
        field_is_required="NON_REQUIRED",
        field_domain="")
    arcpy.management.AddField(
            in_table=parcels_clean,
            field_name="STATE",
            field_type="TEXT",
            field_precision=None,
            field_scale=None,
            field_length=20,
            field_alias="State Code",
            field_is_nullable="NULLABLE",
            field_is_required="NON_REQUIRED",
            field_domain="")

    with arcpy.da.UpdateCursor('parcels_clean',['STATE_CODE','STATE']) as cursor:
        for row in cursor:
            row[0] = 'CT'
            row[1] = 'Connecticut'
            cursor.updateRow(row)
    
def generateLocators():
    global e911_fc


    lprint('\n\n-----------Generating Locators----------')
    e911_ref_string = f'\'{e911_fc}\' PointAddress'
    lprint('\nCreating E911 Point Locator')
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=e911_ref_string,
        field_mapping=['PointAddress.FEATURE_ID CT911_Address_Points_w_FIPS.Site_NGUID',
                       'PointAddress.HOUSE_NUMBER CT911_Address_Points_w_FIPS.Add_Number',
                       'PointAddress.STREET_PREFIX_DIR CT911_Address_Points_w_FIPS.St_PreDir',
                       'PointAddress.STREET_PREFIX_TYPE CT911_Address_Points_w_FIPS.St_PreTyp',
                       'PointAddress.STREET_NAME CT911_Address_Points_w_FIPS.St_Name',
                       'PointAddress.STREET_SUFFIX_TYPE CT911_Address_Points_w_FIPS.St_PosTyp',
                       'PointAddress.STREET_SUFFIX_DIR CT911_Address_Points_w_FIPS.St_PosDir',
                       'PointAddress.SUB_ADDRESS_UNIT CT911_Address_Points_w_FIPS.Unit',
                       'PointAddress.SUB_ADDRESS_ROOM CT911_Address_Points_w_FIPS.Room',
                       'PointAddress.SUBREGION CT911_Address_Points_w_FIPS.County',
                       'PointAddress.REGION CT911_Address_Points_w_FIPS.State',
                       'PointAddress.COUNTRY CT911_Address_Points_w_FIPS.Country',
                       'PointAddress.CITY CT911_Address_Points_w_FIPS.Inc_Muni',
                       'PointAddress.POSTAL CT911_Address_Points_w_FIPS.Post_Code',
                       'PointAddress.FIPS_BLOCK_LVL CT911_Address_Points_w_FIPS.FIPS'],
        out_locator=e911_point_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields='FIPS_BLOCK_LVL',
        precision_type="GLOBAL_EXTRA_HIGH",
        version_compatibility="CURRENT_VERSION"
    )

    
    lprint('\tE911 Point Locator Created Successfully')
    
    lprint('Creating Parcel Locator')
    parcel_ref_str = f"{parcels_clean} Parcel"
    # arcpy.geocoding.CreateLocator(
    #     country_code="USA",
    #     primary_reference_data=parcel_ref_str,
    #     field_mapping=['Parcel.PARCEL_NAME parcels_split.ObjectID',
    #                 'Parcel.HOUSE_NUMBER parcels_split.AddNum',
    #                 'Parcel.STREET_PREFIX_DIR parcels_split.StPreDir',
    #                 'Parcel.STREET_PREFIX_TYPE parcels_split.StPreType',
    #                 'Parcel.STREET_NAME parcels_split.StName',
    #                 'Parcel.STREET_SUFFIX_TYPE parcels_split.StType',
    #                 'Parcel.STREET_SUFFIX_DIR parcels_split.StDir',
    #                 'Parcel.SUB_ADDRESS_UNIT parcels_split.UnitName',
    #                 'Parcel.SUB_ADDRESS_UNIT_TYPE parcels_split.UnitType',
    #                 'Parcel.SUB_ADDRESS_LEVEL parcels_split.LevelName',
    #                 'Parcel.SUB_ADDRESS_LEVEL_TYPE parcels_split.LevelType',
    #                 'Parcel.SUB_ADDRESS_BUILDING_UNIT parcels_split.BuildingUnit',
    #                 'Parcel.SUB_ADDRESS_BUILDING_UNIT_TYPE parcels_split.BuildingType',
    #                 'Parcel.CITY parcels_split.Town_Name',
    #                 'Parcel.REGION_ABBR parcels_split.Mailing_State',
    #                 'Parcel.ZONE parcels_split.Zone',
    #                 'Parcel.POSTAL parcels_split.ZIP_CODE',
    #                 'Parcel.FIPS_TRACT_LVL parcels_split.FIPS'],
    #     out_locator=parcel_locator,
    #     language_code="ENG",
    #     alternatename_tables=None,
    #     alternate_field_mapping=None,
    #     custom_output_fields='FIPS_TRACT_LVL',
    #     precision_type="GLOBAL_EXTRA_HIGH",
    #     version_compatibility="CURRENT_VERSION"
    # )
    parcel_ref_str = f"{parcels_clean} PointAddress"
    arcpy.geocoding.CreateLocator(
        country_code="USA",
        primary_reference_data=parcel_ref_str,
        field_mapping=['PointAddress.HOUSE_NUMBER parcels_split.AddNum',
                       'PointAddress.STREET_PREFIX_DIR parcels_split.StPreDir',
                       'PointAddress.STREET_PREFIX_TYPE parcels_split.StPreType',
                       'PointAddress.STREET_NAME parcels_split.StName',
                       'PointAddress.STREET_SUFFIX_TYPE parcels_split.StType',
                       'PointAddress.STREET_SUFFIX_DIR parcels_split.StDir',
                       'PointAddress.SUB_ADDRESS_UNIT parcels_split.UnitName',
                       'PointAddress.SUB_ADDRESS_UNIT_TYPE parcels_split.UnitType',
                       'PointAddress.SUB_ADDRESS_LEVEL parcels_split.LevelName',
                       'PointAddress.SUB_ADDRESS_LEVEL_TYPE parcels_split.LevelType',
                       'PointAddress.SUB_ADDRESS_BUILDING_UNIT parcels_split.BuildingUnit',
                       'PointAddress.SUB_ADDRESS_BUILDING_UNIT_TYPE parcels_split.BuildingType',
                       'PointAddress.CITY parcels_split.Town_Name',
                       'PointAddress.REGION parcels_split.STATE',
                       'PointAddress.REGION_ABBR parcels_split.STATE_CODE',
                       'PointAddress.ZONE parcels_split.Zone',
                       'PointAddress.POSTAL parcels_split.ZIP_CODE',
                       'PointAddress.FIPS_TRACT_LVL parcels_split.FIPS',
                       'PointAddress.ZONE parcels_split.Zone'],
        out_locator=parcel_locator,
        language_code="ENG",
        alternatename_tables=None,
        alternate_field_mapping=None,
        custom_output_fields="FIPS_TRACT_LVL",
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

    locators_str = ';'.join([f'{l}.loc {os.path.basename(l).split('.')[0]}' for l in [e911_point_locator,parcel_locator,centerline_locator]])

    lprint('\tGenerating Locator')
    arcpy.geocoding.CreateCompositeAddressLocator(
        in_address_locators=locators_str,
        in_field_map=comp_field_map,
        out_composite_address_locator=comp_locator,
        in_result_ordering="E911PointLoc.PointAddress,ParcelLoc.PointAddress,CLLoc.StreetAddress"
        )
    lprint('\tComposite Locator Created Successfully')
    
    lprint('------------------------------------------')
       
def validateSkippedParcels():
    lprint('\n\n-----------Validating Composite Geolocator Against Parcels with Invalid Geometry-----------')
    lprint('\nExporting Parcels with Corrupt Geometries to Table')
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
    lprint('---------------------------------------------------------------------------------------------')
def validateLocator():
    
    lprint('\n\n-------------Validating Output Composite Locator---------------')
    val_input_dl_url = 'https://data.ct.gov/api/v3/views/h8mr-dn95/export.csv?cacheBust=1791188153&accessType=DOWNLOAD'
    val_input = os.path.join(val_dir,'ChildCareAndYouthCampLicensingProgramData.csv')

    lprint(f'\n-Downloading Validation Data from {val_input_dl_url}...')
    with urlopen(val_input_dl_url) as response, open(val_input,'wb') as file:
        file.write(response.read())
    lprint('\tValidation data downloaded successfully.')
        
    with open(os.path.join(val_dir,'readme.txt'),'w') as readme:
        now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
        readme.write(f'{val_input} data downloaded on {now_ts} from {val_input_dl_url}')

    lprint('-Geocoding Addresses')
    val_geocoded = os.path.join(val_ws,'ChildCareAndYouthCampLicensingProgramData_geocoded')
    arcpy.geocoding.GeocodeAddresses(
                                        in_table=val_input,
                                        address_locator=comp_locator,
                                        in_address_fields="'Address or Place' Address2 VISIBLE NONE;" \
                                                            "Address2 <None> VISIBLE NONE;" \
                                                            "Address3 <None> VISIBLE NONE;" \
                                                            "Neighborhood <None> VISIBLE NONE;" \
                                                            "City City VISIBLE NONE;" \
                                                            "County <None> VISIBLE NONE;" \
                                                            "State StateCode VISIBLE NONE;" \
                                                            "ZIP ZipCode VISIBLE NONE;" \
                                                            "ZIP4 <None> VISIBLE NONE;" \
                                                            "Country <None> VISIBLE NONE",
                                        out_feature_class=val_geocoded,
                                        out_relationship_type="STATIC",
                                        country=None,
                                        location_type="ADDRESS_LOCATION",
                                        category=None,
                                        output_fields="ALL",
                                        match_narrative="ADD_MATCH_NARRATIVE"
                                    )

    lprint('-Reading Geocoded Results')

    status_vals = list()
    scores = list()
    locs = list()
    c_dict = {'M':'Matched','U':'Unmatched','T':'Tied'}
    loc_names = ['E911PointLoc','CLLoc','ParcelLoc']

    with arcpy.da.SearchCursor(val_geocoded,['Status','Score','Loc_name']) as cursor:
        for row in cursor:
            status_vals.append(row[0])
            scores.append(row[1])
            locs.append(row[2])

    lprint('\n\n===============Validation Report=================')
    lprint(f'\nTotal Input Addresses: {len(status_vals)}')

    lprint('\nMatch Statuses:')
    for code, desc in c_dict.items():
        count = status_vals.count(code)
        perc = round(count/len(status_vals)*100,2)
        lprint(f'\t-{desc}: {count} ({perc}%)')
    lprint('\nLocators Used for Matched and Tied Results:')

    tot_matched_locs = len(locs) - status_vals.count('U')
    for l in loc_names:
        l_count = locs.count(l)
        l_perc = round(l_count/(tot_matched_locs)*100,2)
        lprint(f'\t-{l}: {l_count} ({l_perc}%)')

    lprint(f'Average Match Score: {round(sum(scores)/len(scores),2)}')
    lprint('\n==================================================')
    
    lprint('\n----------------------------------------------------------------')

    


def main():
    init()
    downloadE911Data()
    preprocessParcels()
    generateLocators()
    validateSkippedParcels()
    validateLocator()
    lprint(f'\n\nLocator Generated. Script Completed Successfully! (Run Time: {(datetime.datetime.now()-now).total_seconds() / 60} minutes)')

if __name__ == '__main__':
    main()
