import datetime
import os
import arcpy
import shutil

DATA_SOURCE_CONFIG = {
    'parcels':'https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0',
    'centerline_src':r'N:\GIS\Addresses\Datasets\Centerline Roads\Centerline_Shapefile_911_output_ReceivedOn_06232026\Centerline_Shapefile_911_output\Centerline_Shapefile_911_output_9_3.gdb',
    'e911_dl_url':'https://data.ct.gov/download/m6xx-nb28/application%2Fx-zip-compressed',
    'census_blocks':'https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/US_Census_Blocks_v1/FeatureServer/0'
}


class GeocoderOutput:
    def __init__(self,
                working_dir,
                data_sources=DATA_SOURCE_CONFIG):
        
        setattr(self,'start_dt',datetime.datetime.now())
        setattr(self,'start_timestamp',self.start_dt.strftime('%Y%m%d%H%M%S'))
        setattr(self,'init_message','')

        self.working_dir = working_dir
        self.data_sources = data_sources
        for key, value in data_sources.items():
            setattr(self,key,value)

        setattr(self,'run_dir',os.path.join(working_dir,f'{self.start_timestamp}_Geolocator'))
        setattr(self,'output_dir',os.path.join(self.run_dir,'ouput_geolocators'))
        setattr(self,'input_dir',os.path.join(self.run_dir,'source_data'))
        setattr(self,'e911_dir',os.path.join(self.input_dir,'E911'))
        setattr(self,'parcel_dir',os.path.join(self.input_dir,'Parcel_CAMA'))
        setattr(self,'cl_dir',os.path.join(self.input_dir,'Centerlines'))
        setattr(self,'val_dir',os.path.join(self.run_dir,'geolocator_validation'))
        setattr(self,'val_ws',os.path.join(self.val_dir,'validation_workspace.gdb'))
        setattr(self,'input_cl_gdb',os.path.join(self.cl_dir,os.path.basename(os.path.normpath(self.centerline_src))))
        setattr(self,'centerline',os.path.join(self.input_cl_gdb,'CT911_roads'))
        setattr(self,'parcel_ws',os.path.join(self.parcel_dir,'Parcel_CAMA_preprocessing.gdb'))
        setattr(self,'parcel_exp_ws',os.path.join(self.parcel_dir,'Parcel_CAMA_export.gdb'))
        setattr(self,'e911_ws',os.path.join(self.e911_dir,'E911_preprocessing.gdb'))
        setattr(self,'e911_point_locator',os.path.join(self.output_dir,'E911PointLoc'))
        setattr(self,'centerline_locator',os.path.join(self.output_dir,'CLLoc'))
        setattr(self,'parcel_locator',os.path.join(self.output_dir,'ParcelLoc'))
        setattr(self,'comp_locator',os.path.join(self.output_dir, 'CTCompLoc'))
        setattr(self,'parcels_exp',os.path.join(self.parcel_exp_ws,'parcels_exp'))
        setattr(self,'parcels_split',os.path.join(self.parcel_ws,'parcels_split'))
        setattr(self,'parcels_geo_check',os.path.join(self.parcel_ws,'parcels_geo_check'))
        setattr(self,'parcels_clean_point',os.path.join(self.parcel_ws,'parcels_clean_point'))
        setattr(self,'e911_fc',os.path.join(self.e911_ws,'CT911_Address_Points_w_FIPS'))
    def lprint(self,val,log_only=False):
        if not log_only: print(val)
        with open(os.path.join(self.run_dir,'runlog.txt'),'a') as log:
            log.write(f'{'\n' if val[0:2] != '\n' else ''}{val}')

    def createDirectories(self):
        def iprint(val):
            print(val)
            self.init_message += f'{'\n' if val[0:2] != '\n' else ''}{val}'
        
        iprint(f'Run Time: {self.start_dt.strftime('%m-%d-%Y %H:%M:%S')}')
        iprint('--------------------Initializing global variables and run directory--------------------')
        
        iprint(f'Creating Run Directory: {self.run_dir}')
        if not os.path.isdir(self.run_dir):
            os.mkdir(self.run_dir)
    
        iprint(f'Creating Output Geolocators Directory: {self.output_dir}')
        if not os.path.isdir(self.output_dir):
            os.mkdir(self.output_dir)
    
        iprint(f'Creating Source Data Directory: {self.input_dir}')
        if not os.path.isdir(self.input_dir):
            os.mkdir(self.input_dir)
    
        iprint(f'Creating E911 Directory: {self.e911_dir}')
        if not os.path.isdir(self.e911_dir):
            os.mkdir(self.e911_dir)
    
        iprint(f'Creating Centerlines Directory: {self.cl_dir}')
        if not os.path.isdir(self.cl_dir):
            os.mkdir(self.cl_dir)

        iprint(f'Creating Parcel & CAMA Directory: {self.parcel_dir}')
        if not os.path.isdir(self.parcel_dir):
            os.mkdir(self.parcel_dir)
    
        iprint(f'Creating validation Directory: {self.val_dir}')
        if not os.path.isdir(self.val_dir):
            os.mkdir(self.val_dir)

        iprint(f'Creating Validation Geodatabase: {self.val_ws}')
        if not os.path.isdir(self.val_ws):
            arcpy.management.CreateFileGDB(self.val_dir,'validation_workspace.gdb')
    
        iprint(f'Copying Centerline Data from {self.centerline_src}')
        shutil.copytree(self.centerline_src,self.input_cl_gdb)
        with open(os.path.join(self.cl_dir,'readme.txt'),'w') as readme:
            now_ts = datetime.datetime.now().strftime('%m-%d-%Y')
            readme.write(f'Centerline data copied on {now_ts} from {self.centerline_src} to this location')

        iprint(f'Creating Parcel & CAMA export geodatabase: {self.parcel_ws}')
        if not os.path.isdir(self.parcel_ws):
            arcpy.management.CreateFileGDB(self.parcel_dir, 'Parcel_CAMA_export.gdb')

        iprint(f'Creating Parcel & CAMA preprocessing geodatabase: {self.parcel_ws}')
        if not os.path.isdir(self.parcel_ws):
            arcpy.management.CreateFileGDB(self.parcel_dir, 'Parcel_CAMA_preprocessing.gdb')

        iprint(f'Creating E911 preprocessing geodatabase: {self.e911_ws}')
        if not os.path.isdir(self.e911_ws):
            arcpy.management.CreateFileGDB(self.e911_dir, 'E911_preprocessing.gdb')
            
        iprint('---------------------------------------------------------------------------------------')

        