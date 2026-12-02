"""The user's workbook is the sole design inventory; cells are data, not code."""
from pathlib import Path
import io
import re
from xml.sax.saxutils import quoteattr
import zipfile
import xml.etree.ElementTree as ET
from .source_edit import digest

NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
Q=lambda s:'{'+NS+'}'+s


def load_sheet(path):
    with zipfile.ZipFile(path) as z:
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            strings=[''.join(t.text or '' for t in n.iter(Q('t'))) for n in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        rows=[]
        for row in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).findall('.//'+Q('row')):
            cells={}
            for cell in row.findall(Q('c')):
                v=cell.find(Q('v'));text=v.text if v is not None else ''
                if cell.get('t')=='s':text=strings[int(text)]
                elif cell.get('t')=='inlineStr':text=''.join(t.text or '' for t in cell.iter(Q('t')))
                cells[''.join(c for c in cell.get('r') if c.isalpha())]=text or ''
            if cells:rows.append(cells)
    if [r.get('A') for r in rows[1:]]!=[f'MR{i:02d}' for i in range(1,61)]:raise ValueError('WORKBOOK_MR01_TO_MR60_REQUIRED')
    return [dict(number=i,mr_id=r['A'],name=r.get('B',''),transformation=r.get('C',''),expected_diagnostic=r.get('D',''),
                 source=r.get('E',''),original_completion=r.get('F','')) for i,r in enumerate(rows[1:],1)]


def updated_sheet(original,destination,statuses):
    """Preserve every original cell except the requested completion column."""
    with zipfile.ZipFile(original) as z:
        contents={n:z.read(n) for n in z.namelist()};infos=z.infolist()
    namespaces={}
    for _,(prefix,uri) in ET.iterparse(io.BytesIO(contents['xl/worksheets/sheet1.xml']),events=['start-ns']):
        namespaces[prefix]=uri
        if not re.fullmatch(r'ns\d+',prefix):ET.register_namespace(prefix,uri)
    tree=ET.fromstring(contents['xl/worksheets/sheet1.xml']);rows=tree.find(Q('sheetData'))
    for row in rows:
        number=int(row.get('r'))
        if number==1:values={'G':'实现状态','H':'验证结果','I':'未完成原因'}
        else:
            s=statuses[f'MR{number-1:02d}'];values={'F':'是' if s.get('completed') else '否','G':s['status'],
              'H':s.get('validation_summary',''),'I':s.get('reason','')}
        for col,value in values.items():
            cell=next((c for c in row if c.get('r')==f'{col}{number}'),None)
            if cell is None:cell=ET.SubElement(row,Q('c'),{'r':f'{col}{number}'})
            for child in list(cell):cell.remove(child)
            cell.set('t','inlineStr');ET.SubElement(ET.SubElement(cell,Q('is')),Q('t')).text=value
    dimension=tree.find(Q('dimension'))
    if dimension is not None:dimension.set('ref','A1:I61')
    serialized=ET.tostring(tree,encoding='utf-8',xml_declaration=True)
    # Preserve even unused namespace declarations: mc:Ignorable and extension
    # values may refer to their prefix lexically, outside XML expanded names.
    root_end=serialized.index(b'>',serialized.index(b'?>')+2)
    declarations=serialized[:root_end]
    for prefix,uri in namespaces.items():
        attr=('xmlns:'+prefix if prefix else 'xmlns').encode()
        if attr+b'=' not in declarations:
            addition=b' '+attr+b'='+quoteattr(uri).encode();serialized=serialized[:root_end]+addition+serialized[root_end:];root_end+=len(addition)
    contents['xl/worksheets/sheet1.xml']=serialized
    with zipfile.ZipFile(destination,'w') as z:
        for info in infos:z.writestr(info,contents[info.filename])
    return dict(original_sha256=digest(Path(original).read_bytes()),updated_sha256=digest(Path(destination).read_bytes()))
