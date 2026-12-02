#!/usr/bin/env python3
"""Execute the actual options overloads with recording peers on Linux/libobjc."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1] / 'NativeBridgeMetalFrontend.mm')
args = parser.parse_args()
source = args.source.read_text()
methods = []
for match in re.finditer(r'^- \(void\)copyFrom(?:Buffer|Texture):', source, re.M):
    end = source.find('\n}', match.start())
    method = source[match.start():end + 2]
    if 'options:(MTLBlitOption)options {' in method:
        # Error strings are opaque to the recording peer; keep the actual branch
        # and selector calls without requiring Apple's constant-string runtime.
        methods.append(re.sub(r'@"[^"]*"', '(id)0', method))
if len(methods) != 2:
    print('FAIL: both buffer/texture options selectors must be implemented')
    sys.exit(1)

peer = r'''
#include <cstdio>
using NSUInteger=unsigned long;
struct MTLSize {NSUInteger width,height,depth;};
struct MTLOrigin {NSUInteger x,y,z;};
using MTLBlitOption=NSUInteger;
constexpr MTLBlitOption MTLBlitOptionNone=0;
@protocol MTLBuffer @end
@protocol MTLTexture @end
extern "C" id class_createInstance(Class,unsigned long);
__attribute__((objc_root_class))
@interface Command {Class isa;@public bool refused;}
+ (id)new;
- (void)refuse:(id)reason;
@end
@implementation Command
+ (id)new{return class_createInstance(self,0);}
- (void)refuse:(id)reason{(void)reason;refused=true;}
@end
struct Record {unsigned calls;id source,destination;NSUInteger offset,row,image,slice,level;MTLSize size;MTLOrigin origin;};
static Record up{},down{};
static Command *command;
__attribute__((objc_root_class))
@interface Blit {Class isa;}
+ (id)new;
- (Command *)commandBuffer;
- (void)copyFromBuffer:(id<MTLBuffer>)s sourceOffset:(NSUInteger)o sourceBytesPerRow:(NSUInteger)row sourceBytesPerImage:(NSUInteger)image sourceSize:(MTLSize)z toTexture:(id<MTLTexture>)d destinationSlice:(NSUInteger)slice destinationLevel:(NSUInteger)level destinationOrigin:(MTLOrigin)origin;
- (void)copyFromTexture:(id<MTLTexture>)s sourceSlice:(NSUInteger)slice sourceLevel:(NSUInteger)level sourceOrigin:(MTLOrigin)origin sourceSize:(MTLSize)z toBuffer:(id<MTLBuffer>)d destinationOffset:(NSUInteger)o destinationBytesPerRow:(NSUInteger)row destinationBytesPerImage:(NSUInteger)image;
@end
@implementation Blit
+ (id)new{return class_createInstance(self,0);}
- (Command *)commandBuffer{return command;}
- (void)copyFromBuffer:(id<MTLBuffer>)s sourceOffset:(NSUInteger)o sourceBytesPerRow:(NSUInteger)row sourceBytesPerImage:(NSUInteger)image sourceSize:(MTLSize)z toTexture:(id<MTLTexture>)d destinationSlice:(NSUInteger)slice destinationLevel:(NSUInteger)level destinationOrigin:(MTLOrigin)origin {
 up={up.calls+1,(id)s,(id)d,o,row,image,slice,level,z,origin};
}
- (void)copyFromTexture:(id<MTLTexture>)s sourceSlice:(NSUInteger)slice sourceLevel:(NSUInteger)level sourceOrigin:(MTLOrigin)origin sourceSize:(MTLSize)z toBuffer:(id<MTLBuffer>)d destinationOffset:(NSUInteger)o destinationBytesPerRow:(NSUInteger)row destinationBytesPerImage:(NSUInteger)image {
 down={down.calls+1,(id)s,(id)d,o,row,image,slice,level,z,origin};
}
METHODS
@end
static bool matches(Record r,id source,id destination) {
 return r.calls==1 && r.source==source && r.destination==destination && r.offset==256 && r.row==512 && r.image==8192 &&
 r.slice==3 && r.level==2 && r.size.width==7 && r.size.height==4 && r.size.depth==1 && r.origin.x==3 && r.origin.y==2 && r.origin.z==0;
}
int main() {
 command=[Command new];Blit *blit=[Blit new];id a=[Command new],b=[Command new];
 for(NSUInteger options : {0ul,8ul}) {
  [blit copyFromBuffer:(id<MTLBuffer>)a sourceOffset:256 sourceBytesPerRow:512 sourceBytesPerImage:8192 sourceSize:MTLSize{7,4,1}
   toTexture:(id<MTLTexture>)b destinationSlice:3 destinationLevel:2 destinationOrigin:MTLOrigin{3,2,0} options:options];
  [blit copyFromTexture:(id<MTLTexture>)b sourceSlice:3 sourceLevel:2 sourceOrigin:MTLOrigin{3,2,0} sourceSize:MTLSize{7,4,1}
   toBuffer:(id<MTLBuffer>)a destinationOffset:256 destinationBytesPerRow:512 destinationBytesPerImage:8192 options:options];
  if(command->refused!=(options!=0) || !matches(up,a,b) || !matches(down,b,a))return 1;
 }
 std::puts("PASS: actual options overloads preserve both copy directions and every layout field; unsupported options refuse without recording");
}
'''
peer = peer.replace('#include <cstdio>', '#include <cstdio>\n#include <initializer_list>')
with tempfile.TemporaryDirectory(prefix='blit-options-') as directory:
    path = Path(directory)
    (path / 'blit.mm').write_text(peer.replace('METHODS', '\n'.join(methods)))
    subprocess.run(['clang++', '-std=c++17', '-fobjc-runtime=gcc', '-Wall', '-Wextra', '-Werror',
                    str(path / 'blit.mm'), '-lobjc', '-o', str(path / 'blit')], check=True)
    sys.exit(subprocess.run([str(path / 'blit')], timeout=5).returncode)
