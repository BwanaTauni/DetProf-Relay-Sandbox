"""W3D.3 entry-point regression. Run from the repository root."""
import tempfile,unittest,base64,io
from pathlib import Path
from src.embroidery import cli
from src.embroidery.dst_io import inspect_dst
from src.embroidery.machine_plan import build_machine_plan, Penetration, Jump, Trim, ColorChange
from src.web import api
from pyembroidery import read_exp, read_pes, STITCH, JUMP, TRIM, COLOR_CHANGE, END

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="12mm" viewBox="0 0 100 60">'
       '<rect x="10" y="10" width="40" height="25" fill="#c03"/>'
       '<rect x="55" y="40" width="35" height="12" fill="#2060c0"/></svg>')


def dst_events(path):
    out=[];x=y=i=0;rs=inspect_dst(path,True)['records']
    while i<len(rs):
        r=rs[i];nx,ny=r['x'],-r['y'];k=r['kind']
        if k=='jump' and i+2<len(rs) and all(t['kind']=='jump' and (t['x'],-t['y'])==(x,y) for t in rs[i:i+3]):
            out.append((x,y,TRIM));i+=3;continue
        out.append((nx,ny,{'stitch':STITCH,'jump':JUMP,'color':COLOR_CHANGE}[k]));i+=1;x,y=nx,ny
    return out+[(x,y,END)]


def normalize_pes(pattern):
    result=[]
    for e in pattern.stitches:
        event=tuple(e)
        if event[2]==JUMP and result and result[-1][2]==TRIM and event[:2]==result[-1][:2]:continue
        result.append(event)
    return result


def machine_events(b):
    x=y=0;out=[]
    for e in b.events:
        if isinstance(e,(Penetration,Jump)):
            out.append(('underlay' if isinstance(e,Penetration) and e.kind==2 else 'stitch' if isinstance(e,Penetration) else 'jump',x,y,e.x,e.y));x,y=e.x,e.y
        elif isinstance(e,Trim):out.append(('trim',x,y,x,y))
        elif isinstance(e,ColorChange):out.append(('color',x,y,x,y))
    return out


class EntryPointTests(unittest.TestCase):
    def test_cli_flags_all_three_formats(self):
        for flags in ([],['--no-min-stops']):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as d:
                root=Path(d);src=root/'sample.svg';src.write_text(SVG,encoding='utf-8',newline='\n')
                dst,exp,pes=[root/f'sample.{ext}' for ext in ('dst','exp','pes')]
                self.assertEqual(cli.main([str(src),str(root/'sample.png'),'--scale','1.1','--quiet',
                                           '--dst',str(dst),'--exp',str(exp),'--pes',str(pes)]+flags),0)
                expected=dst_events(dst)
                self.assertEqual([tuple(e) for e in read_exp(str(exp)).stitches],expected)
                self.assertEqual(normalize_pes(read_pes(str(pes))),expected)

    def test_loaded_machine_preview_uses_declared_physical_size(self):
        state=api.ApiState();loaded=api.load_file(state,{'filename':'sample.svg','file':SVG.encode()})
        data=api.plan_data(state)
        self.assertAlmostEqual(data['machine_mm_per_px'],loaded['width_mm']/data['width'])
        expected=machine_events(build_machine_plan(state.last_plan,data['machine_mm_per_px']))
        self.assertEqual([tuple(e[:5]) for e in data['machine_events']],expected)

    def test_edited_machine_preview_matches_exported_dst(self):
        state=api.ApiState();loaded=api.load_file(state,{'filename':'sample.svg','file':SVG.encode()})
        settings={str(r['id']):dict(r) for r in loaded['regions']}
        r=next(iter(settings.values()));x0,y0,x1,y1=r['bbox'];r['entry']=[x0+1,y0+1];r['exit']=[x1-2,y1-1]
        payload={'width_mm':22.3,'height_mm':13.4,'regions':settings,'thumbnail_frame':{'width':loaded['width'],'height':loaded['height']},'final_quality':True}
        api.render(state,payload)
        data=api.plan_data(state);b=build_machine_plan(state.last_plan,payload['width_mm']/state.last_plan.width)
        expected=machine_events(b)
        self.assertEqual([tuple(e[:5]) for e in data['machine_events']],expected)
        view=api.dst_preview(state,payload)
        self.assertEqual(len(view['stitches']),sum(isinstance(e,Penetration) for e in b.events))
        self.assertEqual(len(view['events']),len(b.events))
        self.assertEqual([(e['kind'],e['x0'],e['y0'],e['x1'],e['y1']) for e in view['events']],[(('stitch' if x[0]=='underlay' else x[0]),*x[1:]) for x in expected])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'edited.dst';raw=api.export(state,{**payload,'format':'DST'});path.write_bytes(base64.b64decode(raw['data']))
            self.assertEqual(dst_events(path),[(e.x,-e.y,STITCH if isinstance(e,Penetration) else JUMP) if isinstance(e,(Penetration,Jump)) else (x[3],-x[4],TRIM if isinstance(e,Trim) else COLOR_CHANGE) for e,x in zip(b.events,expected)]+[(b.end_xy[0],-b.end_xy[1],END)])


if __name__=='__main__':unittest.main()
