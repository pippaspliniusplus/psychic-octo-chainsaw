// Test only. Compile against libmtp 1.1.21 headers.
#include <libmtp.h>
#include <stdlib.h>
#include <unistd.h>
void LIBMTP_Init(void){}
LIBMTP_error_number_t LIBMTP_Detect_Raw_Devices(LIBMTP_raw_device_t **r,int *n){
 *n=2; *r=calloc(2,sizeof(**r)); (*r)[1].device_entry.vendor_id=0x091e;
 (*r)[1].bus_location=1; (*r)[1].devnum=2; return 0;
}
static LIBMTP_devicestorage_t storage={.id=42};
static LIBMTP_mtpdevice_t dev={.storage=&storage};
LIBMTP_mtpdevice_t *LIBMTP_Open_Raw_Device_Uncached(LIBMTP_raw_device_t *r){return r->devnum==2?&dev:NULL;}
int LIBMTP_Get_Storage(LIBMTP_mtpdevice_t *d,int s){return 0;}
LIBMTP_file_t *LIBMTP_Get_Files_And_Folders(LIBMTP_mtpdevice_t *d,uint32_t s,uint32_t p){
 if(s!=42)return NULL;
 LIBMTP_file_t *f=calloc(1,sizeof(*f));
 if(p==0xffffffff){f->item_id=1;f->filename="GARMIN";}
 else if(p==1){f->item_id=2;f->filename="Activity";}
 else if(p==2){f->item_id=3;f->filename="run.fit";f->filesize=47;f->filetype=LIBMTP_FILETYPE_UNKNOWN;}
 else abort();
 LIBMTP_file_t *head=calloc(1,sizeof(*head));head->next=f;head->filename="other";
 return head;
}
void LIBMTP_destroy_file_t(LIBMTP_file_t *f){free(f);}
int LIBMTP_Get_File_To_File_Descriptor(LIBMTP_mtpdevice_t *d,uint32_t id,int fd,LIBMTP_progressfunc_t cb,void const *data){
 if(id!=3)return -1;
 FILE *src=fopen("sample.fit","rb"); char b[47];size_t n=fread(b,1,47,src);fclose(src);
 return write(fd,b,n)==47?0:-1;
}
void LIBMTP_Release_Device(LIBMTP_mtpdevice_t *d){}
