"""Private user artwork paths and USB asset manifest; no GUI dependencies."""
from pathlib import Path
import hashlib,zlib
from settings import data_dir
POSES=('full','mid','empty')
GROUPS=('codex','claude_week','claude_five')
def asset_folder():return data_dir()/'custom-design'
def image_path(key):return asset_folder()/(key+'.png')
def binary_path(key,width,height):return asset_folder()/f'{key}-{width}x{height}.rgb'
def complete(images):return all(images.get(group,{}).get(pose) and image_path(images[group][pose]).is_file() for group in GROUPS[:2] for pose in POSES)
def manifest(config):
    result={}
    for group_index,group in enumerate(GROUPS):
        width,height=(126,84) if group=='claude_five' else (228,152)
        for index,pose in enumerate(POSES):
            key=config.get('custom_images',{}).get(group,{}).get(pose)
            if not key and group=='claude_five':key=config.get('custom_images',{}).get('claude_week',{}).get(pose)
            if not key:continue
            try:raw=binary_path(key,width,height).read_bytes()
            except OSError:continue
            if len(raw)!=width*height*3:continue
            result[group_index*3+index]={'hash':hashlib.sha256(raw).hexdigest(),'width':width,'height':height,'crc':zlib.crc32(raw),'data':raw}
    return result
