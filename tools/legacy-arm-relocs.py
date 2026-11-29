#!/usr/bin/env python3
"""Make ARM REL/JMPREL adjacent for older glibc loaders; preserve code and section bytes.

Usage: legacy-arm-relocs.py INPUT OUTPUT
The existing final writable LOAD is extended past its zero-filled BSS to hold copies of
both relocation tables. Nonallocated file-tail metadata moves outside that LOAD.
No system library, code instruction, symbol address, RELRO or stack flags are changed.
"""
import pathlib, struct, sys

def repair(raw):
    r=bytearray(raw)
    def u16(o): return struct.unpack_from('<H',r,o)[0]
    def u32(o): return struct.unpack_from('<I',r,o)[0]
    def put(o,v): struct.pack_into('<I',r,o,v)
    assert r[:7]==b'\x7fELF\x01\x01\x01' and u16(18)==40 and u16(16)==3, 'requires ARM32 little-endian PIE'
    po,so=u32(28),u32(32); pe,pn,se,sn=u16(42),u16(44),u16(46),u16(48)
    assert pe==32 and se==40
    ph=[(po+i*pe,struct.unpack_from('<8I',r,po+i*pe)) for i in range(pn)]
    loads=[(o,p) for o,p in ph if p[0]==1]
    lo,last=max(loads,key=lambda item:item[1][2]); assert last[6]&2
    dy=next(p for o,p in ph if p[0]==2)
    tags={}
    for o in range(dy[1],dy[1]+dy[4],8):
        tag,val=struct.unpack_from('<II',r,o)
        if tag==0:break
        tags[tag]=(o+4,val)
    def val(t):return tags[t][1]
    assert val(19)==8 and val(20)==17
    rel,nrel,jmp,njmp=val(17),val(18),val(23),val(2)
    assert nrel%8==0 and njmp%8==0 and njmp>0
    if rel+nrel==jmp:
        return bytes(r)  # Linkers with an already-compatible layout need no changes.
    def off(va,size):
        for o,p in loads:
            if p[2]<=va and va+size<=p[2]+p[4]:return p[1]+va-p[2]
        raise AssertionError('table not file-backed')
    a,b=off(rel,nrel),off(jmp,njmp)
    tables=bytes(r[a:a+nrel]+r[b:b+njmp])
    oldend=last[1]+last[4]
    assert all(p[1]+p[4]<=oldend for o,p in loads)
    assert dy[1]+dy[4]<=oldend, 'dynamic metadata must precede moved file tail'
    assert so>=oldend
    assert all(p[4]==0 or p[1]+p[4]<=oldend for o,p in ph), 'unexpected segment in metadata tail'
    dest=(last[1]+last[5]+15)&~15
    assert 0<=dest-oldend<1024*1024
    end=dest+len(tables);delta=end-oldend
    tail=bytes(r[oldend:]);r=r[:oldend]+bytearray(dest-oldend)+tables+tail
    newva=last[2]+dest-last[1]
    put(lo+16,end-last[1]);put(lo+20,end-last[1]);put(32,so+delta)
    put(tags[17][0],newva);put(tags[23][0],newva+nrel)
    for i in range(sn):
        o=so+delta+i*se
        typ,addr,offset,size=u32(o+4),u32(o+12),u32(o+16),u32(o+20)
        assert not (typ!=8 and u32(o+8)&2 and offset>=oldend), 'allocated section in metadata tail'
        if typ==9 and addr==rel:
            assert size==nrel;put(o+12,newva);put(o+16,dest)
        elif typ==9 and addr==jmp:
            assert size==njmp;put(o+12,newva+nrel);put(o+16,dest+nrel)
        elif typ!=8 and offset>=oldend:put(o+16,offset+delta)
    return bytes(r)

if __name__=='__main__':
    src,dst=map(pathlib.Path,sys.argv[1:]); original=src.read_bytes(); fixed=repair(original)
    dst.write_bytes(fixed)
    print('ARM relocation layout: already adjacent' if fixed==original else 'ARM relocation layout: repaired for legacy glibc')
