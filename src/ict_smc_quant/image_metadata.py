"""Bounded image *header* inspection, not image/pixel decoding.

No external codecs, decompression, EXIF value extraction, subprocesses, or
network. Report declared dimensions, container frame count and colour
encoding; never certify compressed pixels or the safety of the file.
"""
from __future__ import annotations

import struct
import zlib

MAX_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 100_000_000
MAX_BLOCKS = 65_536
MAX_FRAMES = 4096


class _Reader:
    def __init__(self, data):
        if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
            raise ValueError("image header size limit")
        self.data = data
        self.blocks = 0

    def need(self, at, size):
        if at < 0 or size < 0 or at > len(self.data) or size > len(self.data)-at:
            raise ValueError("truncated image structure")

    def read(self, at, size):
        self.need(at,size)
        return self.data[at:at+size]

    def unpack(self, fmt, at):
        self.need(at,struct.calcsize(fmt))
        return struct.unpack_from(fmt,self.data,at)

    def byte(self, at):
        self.need(at,1)
        return self.data[at]

    def block(self):
        self.blocks += 1
        if self.blocks > MAX_BLOCKS:
            raise ValueError("image structure count limit")


def _dimensions(w,h):
    if not 0 < w <= MAX_PIXELS or not 0 < h <= MAX_PIXELS or w*h > MAX_PIXELS:
        raise ValueError("image dimensions exceed safety limit")
    return w,h


def _result(fmt,w,h,mode,frames,exif,**kwargs):
    _dimensions(w,h)
    if frames is not None and not 1 <= frames <= MAX_FRAMES:
        raise ValueError("image frame count limit")
    return dict(format=fmt,width=w,height=h,mode=mode,frames=frames,
                exif_present=bool(exif),exif_tags=None,metadata_only=True,
                pixel_validated=False,**kwargs)


def _png(r):
    if r.read(0,8)!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("PNG signature mismatch")
    pos=8; size=len(r.data); dims=None; mode=None; exif=False
    image_data=False; announced=None; frames=0
    while pos<size:
        r.block()
        n,kind=r.unpack(">I4s",pos)
        start=pos+8
        r.need(start,n+4)
        crc,=r.unpack(">I",start+n)
        if zlib.crc32(memoryview(r.data)[pos+4:start+n])!=crc:
            raise ValueError("PNG chunk CRC mismatch")
        if dims is None:
            if kind!=b"IHDR" or n!=13:
                raise ValueError("PNG missing IHDR")
            w,h,depth,col,compression,filter_method,interlace=r.unpack(">IIBBBBB",start)
            dims=_dimensions(w,h)
            legal={0:(1,2,4,8,16),2:(8,16),3:(1,2,4,8),4:(8,16),6:(8,16)}
            if depth not in legal.get(col,()) or compression or filter_method or interlace not in (0,1):
                raise ValueError("invalid PNG image header")
            mode={0:"1" if depth==1 else "I;16" if depth==16 else "L",
                  2:"RGB",3:"P",4:"LA",6:"RGBA"}[col]
        elif kind==b"IHDR":
            raise ValueError("duplicate PNG IHDR")
        elif kind==b"IDAT":
            image_data=True
        elif kind==b"eXIf":
            exif=True
        elif kind==b"acTL":
            if announced is not None or image_data or n!=8:
                raise ValueError("invalid APNG control")
            announced,_=r.unpack(">II",start)
            if not 1<=announced<=MAX_FRAMES:
                raise ValueError("APNG frame count limit")
        elif kind==b"fcTL":
            if announced is None or n!=26:
                raise ValueError("invalid APNG frame header")
            _,fw,fh,x,y=r.unpack(">IIIII",start)
            _dimensions(fw,fh)
            if x+fw>dims[0] or y+fh>dims[1]:
                raise ValueError("APNG frame outside canvas")
            frames+=1
            if frames>announced:
                raise ValueError("APNG frame count mismatch")
        elif kind==b"IEND":
            if n or start+n+4!=size or not image_data or (announced is not None and frames!=announced):
                raise ValueError("PNG incomplete container")
            return _result("PNG",*dims,mode,announced or 1,exif,bit_depth=depth)
        pos=start+n+4
    raise ValueError("PNG missing IEND")


def _jpeg(r):
    if r.read(0,3)!=b"\xff\xd8\xff" or r.data[-2:]!=b"\xff\xd9":
        raise ValueError("JPEG signature or end marker missing")
    pos=2; dims=None; mode=None; exif=False; multipicture=False
    sof={0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf}
    while pos<len(r.data)-2:
        r.block()
        if r.byte(pos)!=255:
            raise ValueError("JPEG expected marker")
        while r.byte(pos)==255:
            r.block();pos+=1
        marker=r.byte(pos);pos+=1
        if marker in (0,0xd8,0xd9) or 0xd0<=marker<=0xd7:
            raise ValueError("invalid JPEG header marker")
        if marker==1: # TEM marker carries no length.
            continue
        n,=r.unpack(">H",pos)
        if n<2:
            raise ValueError("invalid JPEG segment length")
        r.need(pos,n)
        start=pos+2; body=n-2
        if marker in sof:
            if dims is not None or body<6:
                raise ValueError("invalid JPEG frame header")
            depth,h,w,count=r.unpack(">BHHB",start)
            if not count or body!=6+3*count:
                raise ValueError("invalid JPEG component header")
            dims=_dimensions(w,h)
            mode={1:"L",3:"RGB/YCbCr",4:"CMYK/YCCK"}.get(count)
        elif marker==0xe1 and body>=6 and r.read(start,6)==b"Exif\x00\x00":
            exif=True
        elif marker==0xe2 and body>=4 and r.read(start,4)==b"MPF\x00":
            multipicture=True
        elif marker==0xda:
            if dims is None or body<1:
                raise ValueError("JPEG scan without frame")
            components=r.byte(start)
            if not components or components>count or body!=4+2*components or pos+n>len(r.data)-2:
                raise ValueError("invalid JPEG scan header")
            return _result("JPEG",*dims,mode,None if multipicture else 1,exif,
                           bit_depth=depth,component_count=count)
        pos+=n
    raise ValueError("JPEG missing scan header")


def _gif(r):
    if r.read(0,6) not in (b"GIF87a",b"GIF89a"):
        raise ValueError("GIF signature mismatch")
    w,h,flags,_,_=r.unpack("<HHBBB",6)
    _dimensions(w,h)
    pos=13
    if flags&128:
        n=3*(2**((flags&7)+1));r.need(pos,n);pos+=n
    frames=0

    def subblocks(i):
        while True:
            r.block()
            n=r.byte(i);i+=1
            if n==0:return i
            r.need(i,n);i+=n

    while pos<len(r.data):
        r.block()
        kind=r.byte(pos);pos+=1
        if kind==0x3b:
            if pos!=len(r.data) or frames==0:
                raise ValueError("incomplete GIF container")
            return _result("GIF",w,h,"P",frames,False)
        if kind==0x21:
            r.need(pos,1);pos=subblocks(pos+1)
        elif kind==0x2c:
            x,y,fw,fh,local=r.unpack("<HHHHB",pos);pos+=9
            _dimensions(fw,fh)
            if x+fw>w or y+fh>h:
                raise ValueError("GIF frame outside canvas")
            if local&128:
                n=3*(2**((local&7)+1));r.need(pos,n);pos+=n
            elif not flags&128:
                raise ValueError("GIF missing colour table")
            if not 2<=r.byte(pos)<=8:
                raise ValueError("invalid GIF LZW header")
            pos=subblocks(pos+1)
            frames+=1
            if frames>MAX_FRAMES:
                raise ValueError("GIF frame count limit")
        else:
            raise ValueError("invalid GIF block")
    raise ValueError("GIF missing trailer")


def _bmp(r):
    if r.read(0,2)!=b"BM":
        raise ValueError("BMP signature mismatch")
    size,_,_,offset=r.unpack("<IHHI",2)
    dib,=r.unpack("<I",14)
    if size!=len(r.data) or offset>=size or offset<14+dib:
        raise ValueError("invalid BMP container bounds")
    r.need(14,dib)
    if dib==12:
        w,h,planes,bits=r.unpack("<HHHH",18)
    elif dib in (40,52,56,108,124):
        w,h,planes,bits=r.unpack("<iiHH",18)
        h=abs(h)
    else:
        raise ValueError("unsupported BMP DIB header")
    if planes!=1 or bits not in (1,4,8,16,24,32):
        raise ValueError("invalid BMP image header")
    mode="P" if bits<=8 else "RGB" if bits<32 else "RGB/alpha-unknown"
    return _result("BMP",w,h,mode,1,False,bits_per_pixel=bits)


def _tiff(r):
    signature=r.read(0,4)
    if signature==b"II*\x00":e="<"
    elif signature==b"MM\x00*":e=">"
    else:raise ValueError("unsupported TIFF header")
    offset,=r.unpack(e+"I",4)
    frames=0;seen=set();first=None;exif=False
    while offset:
        r.block()
        if offset<8 or offset in seen:
            raise ValueError("invalid or cyclic TIFF directory")
        seen.add(offset)
        count,=r.unpack(e+"H",offset)
        if not 1<=count<=4096:
            raise ValueError("TIFF directory count limit")
        start=offset+2;r.need(start,12*count+4)
        values={}
        for i in range(count):
            r.block();at=start+12*i
            tag,kind,n=r.unpack(e+"HHI",at)
            if tag not in (256,257,262,277,34665):continue
            if tag in values or kind not in (3,4) or n!=1:
                raise ValueError("invalid TIFF metadata value")
            value,=r.unpack(e+("H" if kind==3 else "I"),at+8)
            values[tag]=value
        w,h=_dimensions(values.get(256,0),values.get(257,0))
        photo=values.get(262);samples=values.get(277)
        mode={0:"L",1:"L",2:"RGB",3:"P",5:"CMYK",6:"YCbCr"}.get(photo)
        if photo==2 and samples==4:mode="RGB/extra-sample"
        if first is None:first=(w,h,mode)
        exif=exif or bool(values.get(34665))
        frames+=1
        if frames>MAX_FRAMES:
            raise ValueError("TIFF frame count limit")
        offset,=r.unpack(e+"I",start+12*count)
    if first is None:
        raise ValueError("TIFF missing image directory")
    return _result("TIFF",*first,frames,exif)


def _webp(r):
    if r.read(0,4)!=b"RIFF" or r.read(8,4)!=b"WEBP":
        raise ValueError("WebP signature mismatch")
    size,=r.unpack("<I",4)
    if size+8!=len(r.data):
        raise ValueError("invalid WebP container length")
    pos=12;dims=None;image=None;alpha=False;animated=False;anim_header=False;frames=0;exif=False
    def u24(at):return int.from_bytes(r.read(at,3),"little")
    while pos<len(r.data):
        r.block()
        kind,n=r.unpack("<4sI",pos);start=pos+8
        r.need(start,n+(n&1))
        if kind==b"VP8X":
            if dims is not None or pos!=12 or n!=10:
                raise ValueError("invalid WebP extended header")
            flags=r.byte(start)
            if flags&0xc1 or r.read(start+1,3)!=b"\x00"*3:
                raise ValueError("invalid WebP reserved bits")
            dims=_dimensions(u24(start+4)+1,u24(start+7)+1)
            alpha=bool(flags&0x10);animated=bool(flags&2)
        elif kind in (b"VP8 ",b"VP8L"):
            if image is not None or animated:
                raise ValueError("unexpected WebP image chunk")
            if kind==b"VP8 ":
                if n<10 or r.byte(start)&1 or r.read(start+3,3)!=b"\x9d\x01\x2a":
                    raise ValueError("invalid WebP VP8 frame header")
                w,h=r.unpack("<HH",start+6);image=_dimensions(w&0x3fff,h&0x3fff)
            else:
                if n<5 or r.byte(start)!=0x2f:
                    raise ValueError("invalid WebP VP8L header")
                packed,=r.unpack("<I",start+1)
                if packed>>29:
                    raise ValueError("invalid WebP VP8L version")
                image=_dimensions((packed&0x3fff)+1,((packed>>14)&0x3fff)+1)
                alpha=alpha or bool(packed&(1<<28))
        elif kind==b"ANIM":
            if not animated or anim_header or n!=6:
                raise ValueError("invalid WebP animation header")
            anim_header=True
        elif kind==b"ANMF":
            if not anim_header or dims is None or n<16:
                raise ValueError("invalid WebP animation frame")
            x,y=2*u24(start),2*u24(start+3)
            fw,fh=_dimensions(u24(start+6)+1,u24(start+9)+1)
            if x+fw>dims[0] or y+fh>dims[1]:
                raise ValueError("WebP frame outside canvas")
            frames+=1
            if frames>MAX_FRAMES:
                raise ValueError("WebP frame count limit")
        elif kind==b"ALPH":alpha=True
        elif kind==b"EXIF":exif=True
        pos=start+n+(n&1)
    if animated:
        if not frames or image is not None:
            raise ValueError("WebP animation has no frames")
    else:
        if image is None or (dims is not None and dims!=image):
            raise ValueError("WebP image dimensions missing or inconsistent")
        dims=image;frames=1
    return _result("WEBP",*dims,"RGBA" if alpha else "RGB",frames,exif)


def inspect_image(data: bytes, media_type: str) -> dict[str, object] | None:
    """Return header metadata for supported containers; unknown stays unknown."""
    parser={"image/png":_png,"image/jpeg":_jpeg,"image/gif":_gif,
            "image/bmp":_bmp,"image/tiff":_tiff,"image/webp":_webp}.get(media_type)
    if parser is None:
        return None
    return parser(_Reader(data))
