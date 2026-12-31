"""Metadata-only fixtures contain no executable codecs or external content."""
import struct
import zlib

import pytest

from ict_smc_quant.multimedia import decode_bytes, decode_batch


def png_chunk(kind, data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))


def png(width=2,height=3,exif=False):
    h=struct.pack(">IIBBBBB",width,height,8,2,0,0,0)
    data=zlib.compress(b"\x00"+b"\x00"*6)
    return b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",h)+(png_chunk(b"eXIf",b"header") if exif else b"")+png_chunk(b"IDAT",data)+png_chunk(b"IEND",b"")


def jpeg_segment(marker, body):
    return bytes((255,marker))+struct.pack(">H",len(body)+2)+body


def jpeg():
    sof=struct.pack(">BHHB",8,3,2,3)+b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sos=b"\x03\x01\x00\x02\x00\x03\x00\x00\x3f\x00"
    return b"\xff\xd8"+jpeg_segment(0xe1,b"Exif\x00\x00header")+jpeg_segment(0xc0,sof)+jpeg_segment(0xda,sos)+b"\x00\xff\xd9"


def gif(frames=2):
    header=b"GIF89a"+struct.pack("<HHBBB",2,3,0x80,0,0)+b"\x00"*6
    image=b"," + struct.pack("<HHHHB",0,0,2,3,0)+b"\x02\x01\x00\x00"
    return header+image*frames+b";"


def bmp():
    dib=struct.pack("<IiiHHIIiiII",40,2,3,1,24,0,24,0,0,0,0)
    return b"BM"+struct.pack("<IHHI",78,0,0,54)+dib+b"\x00"*24


def tiff(endian="<",cycle=False):
    sig=b"II" if endian=="<" else b"MM"
    entries=[(256,2),(257,3),(262,2),(277,3)]
    body=struct.pack(endian+"H",len(entries))
    for tag,val in entries:
        body+=struct.pack(endian+"HHII",tag,4,1,val)
    body+=struct.pack(endian+"I",8 if cycle else 0)
    return sig+struct.pack(endian+"HI",42,8)+body


def webp_chunk(tag,body):
    return tag+struct.pack("<I",len(body))+body+(b"\x00" if len(body)%2 else b"")


def webp():
    # VP8L header declares 2x3 RGB; payload deliberately not decoded.
    packed=1 | (2<<14)
    chunks=webp_chunk(b"VP8L",b"\x2f"+struct.pack("<I",packed))
    return b"RIFF"+struct.pack("<I",len(chunks)+4)+b"WEBP"+chunks


@pytest.mark.parametrize("name,data,fmt,frames",[
 ("a.png",png(exif=True),"PNG",1),("a.jpg",jpeg(),"JPEG",1),
 ("a.gif",gif(),"GIF",2),("a.bmp",bmp(),"BMP",1),
 ("a.tiff",tiff(),"TIFF",1),("b.tiff",tiff(">"),"TIFF",1),
 ("a.webp",webp(),"WEBP",1),
])
def test_header_only_metadata_without_pillow(name,data,fmt,frames,monkeypatch):
    import builtins
    original=builtins.__import__
    def guarded(name,*args,**kwargs):
        if name=="PIL" or name.startswith("PIL."):
            pytest.fail("Quarantined codec imported")
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,"__import__",guarded)
    result=decode_bytes(name,data)
    assert result.decoder=="image-metadata" and result.text==""
    assert result.metadata["format"]==fmt
    assert (result.metadata["width"],result.metadata["height"])==(2,3)
    assert result.metadata["frames"]==frames
    assert result.metadata["pixel_validated"] is False
    assert result.metadata["metadata_only"] is True
    assert result.metadata["exif_present"]==(fmt in ("PNG","JPEG"))
    assert result.metadata["exif_tags"] is None


@pytest.mark.parametrize("name,data",[
    ("bad.png",png()[:-1]),("bad.jpg",jpeg()[:-1]),("bad.gif",gif()[:-1]),
    ("bad.bmp",bmp()[:30]),("bad.tiff",tiff(cycle=True)),
    ("bad.webp",webp()[:-1]),("huge.png",png(100000,100000)),
    ("wrong.png",b"not a PNG"),
])
def test_bad_or_over_limit_header_never_certifies_image(name,data):
    result=decode_batch([(name,data),("ok.txt",b"ok")])
    assert len(result.failures)==1 and len(result.decoded)==1


def test_png_crc_error_and_duplicate_header_rejected():
    raw=png()
    bad=raw[:29]+bytes((raw[29]^1,))+raw[30:]
    with pytest.raises(ValueError):decode_bytes("wrong.png",bad)
    with pytest.raises(ValueError):decode_bytes("wrong.png",raw[:33]+raw[8:33]+raw[33:])


def test_apng_declared_frames_and_exif():
    raw=png()
    animation=png_chunk(b"acTL",struct.pack(">II",2,0))
    def frame(seq):
        return png_chunk(b"fcTL",struct.pack(">IIIIIHHBB",seq,2,3,0,0,1,10,0,0))
    animated=raw[:33]+animation+frame(0)+raw[33:-12]+frame(1)+png_chunk(b"fdAT",struct.pack(">I",2)+b"x")+raw[-12:]
    result=decode_bytes("animated.png",animated)
    assert result.metadata["frames"]==2
    with pytest.raises(ValueError):
        decode_bytes("bad.png",raw[:33]+animation+frame(0)+raw[33:])


def test_animated_webp_metadata():
    header=webp_chunk(b"VP8X",b"\x1a\x00\x00\x00\x01\x00\x00\x02\x00\x00")
    control=webp_chunk(b"ANIM",b"\x00"*6)
    frame_header=b"\x00"*6+b"\x01\x00\x00\x02\x00\x00"+b"\x01\x00\x00\x00"
    frame=webp_chunk(b"ANMF",frame_header+webp()[12:])
    chunks=header+control+frame*2+webp_chunk(b"EXIF",b"header")
    raw=b"RIFF"+struct.pack("<I",len(chunks)+4)+b"WEBP"+chunks
    info=decode_bytes("a.webp",raw).metadata
    assert (info["width"],info["height"],info["frames"],info["mode"],info["exif_present"])==(2,3,2,"RGBA",True)


def test_multi_page_tiff_and_exif_presence():
    a=tiff()
    second_offset=len(a)
    first=a[:-4]+struct.pack("<I",second_offset)
    b=tiff()[8:]
    multi=first+b
    assert decode_bytes("multi.tiff",multi).metadata["frames"]==2
    entry=struct.pack("<HHII",34665,4,1,1)
    exif=tiff()[:8]+struct.pack("<H",5)+tiff()[10:-4]+entry+b"\x00"*4
    assert decode_bytes("exif.tiff",exif).metadata["exif_present"] is True


def test_truncated_headers_and_pathological_block_limit(monkeypatch):
    from ict_smc_quant import image_metadata
    for name,raw in [("a.png",png()),("a.jpg",jpeg()),("a.gif",gif()),
                     ("a.bmp",bmp()),("a.tiff",tiff()),("a.webp",webp())]:
        for n in range(1,len(raw)):
            batch=decode_batch([(name,raw[:n])])
            assert len(batch.decoded)+len(batch.failures)==1
            if batch.decoded:
                assert batch.decoded[0].metadata.get("pixel_validated") is False
    monkeypatch.setattr(image_metadata,"MAX_BLOCKS",2)
    with pytest.raises(ValueError,match="structure count limit"):
        decode_bytes("many.gif",gif())
    monkeypatch.setattr(image_metadata,"MAX_BLOCKS",100)
    monkeypatch.setattr(image_metadata,"MAX_FRAMES",1)
    with pytest.raises(ValueError,match="frame count limit"):
        decode_bytes("many.gif",gif())


def test_unsupported_image_stays_metadata_only():
    result=decode_bytes("fixture.ico",b"\x00\x00\x01\x00")
    assert result.metadata["metadata_only"] and not result.metadata["pixel_validated"]
    assert "width" not in result.metadata


def test_legacy_media_extra_has_no_vulnerable_codec():
    from importlib.metadata import requires
    dependencies=requires("ict-smc-quant-trader") or []
    assert not any(req.lower().startswith("pillow") for req in dependencies)


@pytest.mark.parametrize("suffix,expected",[
    (".png","image/png"),(".jpg","image/jpeg"),(".jpeg","image/jpeg"),
    (".jpe","image/jpeg"),(".gif","image/gif"),(".bmp","image/bmp"),
    (".tiff","image/tiff"),(".tif","image/tiff"),(".webp","image/webp"),
    (".ico","image/vnd.microsoft.icon")
])
def test_image_suffix_fallback_is_portable_when_os_registry_missing(monkeypatch,suffix,expected):
    from ict_smc_quant import multimedia
    monkeypatch.setattr(multimedia.mimetypes,"guess_type",lambda _: (None,None))
    filename="malformed"+suffix.upper()
    assert multimedia.detect_media_type(filename,b"R")==expected
    if suffix!=".ico":
        with pytest.raises(ValueError):
            decode_bytes(filename,b"R")
    else:
        assert decode_bytes(filename,b"R").metadata["pixel_validated"] is False
    # A recognized signature wins even if the suffix and OS registry disagree.
    assert multimedia.detect_media_type(filename,b"%PDF-1.7")=="application/pdf"
