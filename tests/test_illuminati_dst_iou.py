"""Silhouette IoU regression between the committed Illuminati DST and target."""
import tempfile
import unittest
from pathlib import Path

from src.embroidery.dst_io import export_dst, inspect_dst
from src.embroidery.planner import plan_embroidery_png
from src.embroidery.png_io import read_png_rgba

ROOT = Path(__file__).resolve().parents[1]
DST = ROOT / 'renders/illuminati.dst'
REFERENCE = ROOT / 'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png'


def _line(x0, y0, x1, y1, width, out):
    """Rasterize one DST stitch segment with integer Bresenham steps."""
    dx, dy = abs(x1-x0), abs(y1-y0)
    sx, sy, err = (1 if x0<x1 else -1), (1 if y0<y1 else -1), dx-dy
    while True:
        out[y0*width+x0] = 1
        if (x0,y0)==(x1,y1): break
        e2=2*err
        if e2>-dy: err-=dy; x0+=sx
        if e2<dx: err+=dx; y0+=sy


def _dst_mask(path, width, height):
    """Decode DST stitch records into the reference PNG coordinate plane."""
    records=inspect_dst(path,include_records=True)['records']
    xs=[r['x'] for r in records]; ys=[r['y'] for r in records]
    x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
    mask=bytearray(width*height); prev=(0,0)
    for r in records:
        cur=(r['x'],r['y'])
        if r['kind']=='stitch':
            ax=round((prev[0]-x0)/(x1-x0)*(width-1))
            ay=round((y1-prev[1])/(y1-y0)*(height-1))
            bx=round((cur[0]-x0)/(x1-x0)*(width-1))
            by=round((y1-cur[1])/(y1-y0)*(height-1))
            _line(ax,ay,bx,by,width,mask)
        prev=cur
    # A one-pixel cross models the sewn thread width in the flat target mask.
    widened=bytearray(mask)
    for i,value in enumerate(mask):
        if value:
            x,y=i%width,i//width
            if x: widened[i-1]=1
            if x+1<width: widened[i+1]=1
            if y: widened[i-width]=1
            if y+1<height: widened[i+width]=1
    return widened


class IlluminatiDstIoU(unittest.TestCase):
    """Ensure the machine file retains the foreground silhouette at >0.97 IoU."""
    def test_committed_dst_matches_flat_illuminati_reference(self):
        width,height,rgba=read_png_rgba(REFERENCE)
        target=bytearray(width*height)
        for i in range(width*height): target[i]=rgba[i*4+3]>64
        predicted=_dst_mask(DST,width,height)
        inter=sum(a and b for a,b in zip(target,predicted))
        union=sum(a or b for a,b in zip(target,predicted))
        self.assertGreater(inter/union,0.97)

    def test_committed_dst_has_no_long_air_stitches(self):
        """W54: в файле машины нет стежков длиннее 6.5 мм по воздуху."""
        records=inspect_dst(DST,include_records=True)['records']
        prev=(0,0)
        for record in records:
            point=(record['x'],record['y'])
            if record['kind']=='stitch':
                length=((point[0]-prev[0])**2+(point[1]-prev[1])**2)**0.5/10
                self.assertLessEqual(length,6.5+1e-9)
            prev=point

    def test_dst_regenerates_deterministically(self):
        plan=plan_embroidery_png(REFERENCE)
        with tempfile.TemporaryDirectory() as folder:
            rebuilt=Path(folder)/'illuminati.dst'
            rebuilt2=Path(folder)/'illuminati2.dst'
            export_dst(plan,rebuilt,label='ILLUMINATI-LOGO')
            export_dst(plan,rebuilt2,label='ILLUMINATI-LOGO')
            self.assertEqual(rebuilt.read_bytes(),rebuilt2.read_bytes())
            # Wave 2A (C-01): PNG region construction corrected the coverage map the
            # committed golden was routed with (spurious background splits inflated
            # stitch records). The golden file itself is unchanged; the rebuilt
            # geometry must keep its bounds, end point, colour count and silhouette.
            new=inspect_dst(rebuilt); old=inspect_dst(DST)
            self.assertEqual(new['bounds_01mm'],old['bounds_01mm'])
            self.assertEqual(new['end_01mm'],old['end_01mm'])
            self.assertEqual(new['counts']['color'],old['counts']['color'])
            width,height,rgba=read_png_rgba(REFERENCE)
            target=bytearray(width*height)
            for i in range(width*height): target[i]=rgba[i*4+3]>64
            predicted=_dst_mask(rebuilt,width,height)
            inter=sum(a and b for a,b in zip(target,predicted))
            union=sum(a or b for a,b in zip(target,predicted))
            self.assertGreater(inter/union,0.97)
            prev=(0,0)
            for record in inspect_dst(rebuilt,include_records=True)['records']:
                point=(record['x'],record['y'])
                if record['kind']=='stitch':
                    length=((point[0]-prev[0])**2+(point[1]-prev[1])**2)**0.5/10
                    self.assertLessEqual(length,6.5+1e-9)
                prev=point


if __name__=='__main__': unittest.main()
