"""Make the editable paper from exactly the content used for the web study.

Regenerate study384.py --final, then node bench/study_figures.cjs first.
Pass --arena to choose the site that hosts the game and data links.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin

from docx import Document
from docx.shared import Mm, Pt, RGBColor
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT as VA
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "public"
FIG = ROOT / "tmp/study-word"
OUT = ROOT / "output/docx/JEPAfish-Study.docx"
INK, GOLD, GRAY = "221F1B", "854908", "625547"
W = 182


def elem(tag, **attrs):
    item = OxmlElement("w:" + tag)
    for key, value in attrs.items():
        item.set(qn("w:" + key), str(value))
    return item


def style_run(r, size, bold=False, color=INK, face="Times New Roman"):
    r.font.name = face
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = RGBColor.from_string(color)
    return r


def para(parent, style="Normal", before=0, after=4, spacing=1.06):
    p = parent.add_paragraph(style=style)
    f = p.paragraph_format
    f.space_before, f.space_after = Pt(before), Pt(after)
    f.line_spacing = spacing
    return p


def tight(p):
    f = p.paragraph_format
    f.space_before = f.space_after = Pt(0)
    f.line_spacing = Pt(1)
    f.widow_control = False
    p._p.get_or_add_pPr().append(elem("rPr"))
    p._p.pPr[-1].append(elem("sz", val=2))


def blank_cell(cell):
    for node in list(cell._tc):
        if node.tag == qn('w:p'):
            cell._tc.remove(node)


def frame(parent, rows, widths, pad=22):
    table = parent.add_table(rows=rows, cols=len(widths))
    table.autofit = False
    for col, mm in zip(table.columns, widths):
        col.width = Mm(mm)
        for cell in col.cells:
            cell.width = Mm(mm)
            cell.vertical_alignment = VA.CENTER
    margin = elem("tblCellMar")
    for side in ("top","bottom","left","right"):
        margin.append(elem(side, w=pad if side in ("top","bottom") else min(42,pad*2), type="dxa"))
    table._tbl.tblPr.append(margin)
    for row in table.rows:
        row._tr.get_or_add_trPr().append(elem("cantSplit"))
    return table


def link(p, caption, address, size=10, bold=False):
    rid = p.part.relate_to(urljoin(ARENA,address), RT.HYPERLINK, is_external=True)
    wrapper = elem("hyperlink")
    wrapper.set(qn("r:id"), rid)
    r = style_run(p.add_run(caption),size,bold,GOLD)
    r.underline = True
    wrapper.append(r._r)
    p._p.append(wrapper)


def text(p, e, size, bold=False, color=INK):
    def run(s):
        if s:
            style_run(p.add_run(s.replace("\n"," ")),size,bold,color)
    run(e.text)
    for c in e:
        if c.tag == "a":
            link(p,c.text_content(),c.get("href"),size,bold)
        elif c.tag == "br":
            p.add_run().add_break()
        else:
            text(p,c,size,bold or c.tag in ("strong","b"),color)
        run(c.tail)


def title(p, label, size, accent=False):
    p.paragraph_format.keep_with_next = True
    style_run(p.add_run(label),size,True,GOLD if accent else INK)


def pic(parent, src, width, alt, align=Align.CENTER):
    p = para(parent, after=2, spacing=1)
    p.alignment = align
    image = p.add_run().add_picture(str(src),width=Mm(width))
    image._inline.docPr.set('descr',alt)
    return p


class Paper:
    def __init__(self, source):
        self.body = html.document_fromstring(source.decode("utf-8")).xpath("//main")[0]
        self.doc = d = Document()
        self.cols = 1
        self.figures = {}
        for node in self.body.iter():
            if (node.get("class") in ("diagram","bars") or
                node.tag == "svg" and node.getparent().tag != "g" and not node.xpath("ancestor::svg")):
                self.figures[node] = FIG / f"figure-{len(self.figures)}.png"
        assert len(self.figures)==15
        self.tables = {t:i for i,t in enumerate(self.body.xpath(".//table"))}
        assert len(self.tables)==9
        self.page = 1
        d.core_properties.author = "Justin Diamond"
        d.core_properties.title = self.body[0][1].text_content()
        d.core_properties.subject = "OpenBench round robin, evaluation, representation learning and alpha-beta search"
        section = d.sections[0]
        section.page_width, section.page_height = Mm(210),Mm(297)
        section.top_margin = Mm(15)
        section.bottom_margin = Mm(15)
        section.left_margin = section.right_margin = Mm(14)
        section.header_distance = section.footer_distance = Mm(7)
        d.settings.element.append(elem("autoHyphenation",val=0))
        for name in ("Normal","Heading 1","Heading 2","Title","Caption","Header","Footer"):
            s = d.styles[name]
            s.font.name, s.font.size = "Times New Roman",Pt(10.5)
            s.font.color.rgb = RGBColor.from_string(INK)
            s.font.italic = False
            for prop in s.element.xpath(".//w:rFonts"):
                for attr in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme"):
                    prop.attrib.pop(qn("w:"+attr),None)
            for border in s.element.xpath("w:pPr/w:pBdr"):
                border.getparent().remove(border)
        hp=section.header.paragraphs[0]
        hp.paragraph_format.tab_stops.clear_all()
        style_run(hp.add_run("JEPAfish Arena"),8,True,GRAY,"Arial")
        hp._p.append(elem("ptab",alignment="right",relativeTo="margin",leader="none"))
        style_run(hp.add_run("Predictive representations in chess"),8,False,GRAY,"Arial")
        fp=section.footer.paragraphs[0]
        fp.alignment=Align.CENTER
        for field in ("PAGE","NUMPAGES"):
            if field=="NUMPAGES":
                style_run(fp.add_run("   /   "),8,False,GRAY,"Arial")
            fp._p.append(elem("fldSimple",instr=field))

    def section(self, count=1, newpage=False):
        if self.cols==count and not newpage:
            return
        if newpage:
            self.page += 1
        section=self.doc.add_section(WD_SECTION.NEW_PAGE if newpage else WD_SECTION.CONTINUOUS)
        tight(self.doc.paragraphs[-1])
        cols=section._sectPr.find(qn("w:cols"))
        cols.set(qn("w:num"),str(count))
        cols.set(qn("w:space"),"350")
        self.cols=count

    def grid(self,t,parent,width):
        i=self.tables[t]
        rows=t.xpath("./thead/tr|./tbody/tr")
        weights=[
            [25,18,17,16,10,14], [29,18,18,17,18], [16,8,15,19,13,10,19],
            [30,16,27,27],[30,16,27,27],[16,12,12,12,12,10,26],
            [28,30,21,21],[4,16,12,9,8,5,9,5.5,6,6,6,7,5],[4,15,7,6,13,10,10,12,14,9]
        ][i]
        half=width<100
        size = 7.5 if half else {7:6.5,8:7}.get(i,8.5)
        tab=frame(parent,len(rows),[width*w/sum(weights) for w in weights],18 if half else 56 if i==8 else 41)
        tab.rows[0]._tr.get_or_add_trPr().append(elem("tblHeader"))
        for j,(tr,row) in enumerate(zip(rows,tab.rows)):
            active=i==7 and tr[1].text_content()=="JEPAfish"
            assert len(tr)==len(weights)
            for k,(td,cell) in enumerate(zip(tr,row.cells)):
                bg="F2D7AE" if active else "DDD4C6" if not j else "F5F2EE" if j%2==0 else "FFFFFF"
                cell._tc.get_or_add_tcPr().append(elem("shd",fill=bg))
                p=cell.paragraphs[0]
                p.paragraph_format.space_after=Pt(0)
                p.paragraph_format.line_spacing=1.02
                p.paragraph_format.keep_with_next=not j
                if k and not (i in (0,6,7,8) and k==1 or i==0 and k==2):
                    p.alignment=Align.RIGHT
                text(p,td,size,not j or active)
        tight(parent.add_paragraph())

    def pair(self, e):
        t=frame(self.doc,1,[88,6,88],0)
        for k,child in zip((0,2),e):
            c=t.cell(0,k)
            c.vertical_alignment=VA.TOP
            blank_cell(c)
            self.render(child,c,88)
            if c._tc[-1].tag!=qn("w:p"):
                tight(c.add_paragraph())
        tight(self.doc.add_paragraph())

    def board(self,e):
        gallery=self.page==13
        side=41 if gallery else 46 if self.page==5 else 60
        table=frame(self.doc,1,[side+3,5,W-side-8],24)
        left,right=table.cell(0,0),table.cell(0,2)
        blank_cell(left)
        blank_cell(right)
        img,words=e
        pic(left,self.figures[img],side,words[0].text_content())
        for item in words:
            if item.tag=="a":
                continue
            if item.tag.startswith("h"):
                title(para(right,after=3),item.text_content(),12)
            else:
                byline=item.get("class")=="byline"
                text(para(right,after=3),item,8.5 if byline else 9.5 if gallery else 10.5,byline or item.get('class')=="big",GOLD if byline else INK)
        self.links(words,right)
        p=self.doc.add_paragraph()
        tight(p)
        if gallery:
            p.paragraph_format.space_after=Pt(6)

    def links(self,e,parent):
        p=para(parent,after=2)
        if parent is self.doc:
            p.alignment=Align.CENTER
        for j,a in enumerate(e.findall("a")):
            if j:
                style_run(p.add_run("     "),9)
            link(p,a.text_content(),a.get("href"),9)

    def render(self,e,parent=None,width=W):
        parent=parent if parent is not None else self.doc
        tag=e.tag
        classes=(e.get("class") or "").split()
        if tag in ("h2","h3"):
            major=tag=="h2"
            p=para(parent,"Heading 1" if major else "Heading 2",before=3,after=6 if major else 3)
            if self.page==1 and major:
                p.alignment=Align.CENTER
            title(p,e.text_content(),15 if major else 11,not major)
        elif tag in ("p","figcaption"):
            cap=tag=="figcaption" or "caption" in classes
            size=9 if cap else {1:11, 2:11, 3:11.5, 4:11, 5:10.5, 6:11, 7:10, 8:11, 10:10.5, 11:10}.get(self.page,10.5)
            p=para(parent,"Caption" if cap else "Normal",after=4 if cap else 5, spacing=1.13 if self.page in (1,2,3,4,6,8,10) else 1.08)
            if "equation" in classes:
                p.alignment=Align.CENTER
            text(p,e,size,("equation" in classes),GRAY if cap else INK)
        elif tag=="table":
            self.grid(e,parent,width)
        elif "boards" in classes:
            self.board(e)
        elif e in self.figures:
            pic(parent,self.figures[e],width if width<100 else 165 if self.page==7 else W,
                e.get('aria-label') or ("How the engine makes a decision" if self.page==1 else "Chess engine comparison"))
        elif "methods" in classes:
            self.pair(e)
        elif "prose" in classes:
            children=list(e)
            if "related" in classes:
                self.section(newpage=True)
            if children[0].tag=="h2":
                self.render(children.pop(0))
            self.section(2)
            for item in children:
                self.render(item)
            self.section()
        elif tag=="footer" or "paper-links" in classes:
            self.links(e,parent)
        elif "snapshot" in classes:
            p=pic(self.doc,WEB/"arena-study.png",103,e[0].get("alt"))
            d=p._p.xpath(".//wp:docPr")[0]
            ref=OxmlElement("a:hlinkClick")
            ref.set(qn("r:id"),p.part.relate_to(urljoin(ARENA,e.get("href")),RT.HYPERLINK,is_external=True))
            d.append(ref)
        elif tag=="span":
            text(para(parent,after=1),e,8.5,True,GOLD if "JEPA" in e.text_content() else "345861")
        else:
            assert tag in ("div","section","figure"),tag
            for child in e:
                self.render(child,parent,width)

    def begin(self):
        head=self.body[0]
        t=frame(self.doc,1,[34,W-34],0)
        c=t.cell(0,0)
        blank_cell(c)
        pic(c,WEB/head[0].get("src"),32,"JEPAfish leopardfish logo")
        right=t.cell(0,1)
        blank_cell(right)
        p=para(right,"Title",after=2)
        p.alignment=Align.CENTER
        text(p,head[1],21,True)
        for i,r in enumerate(head[2:]):
            p=para(right,after=2)
            p.alignment=Align.CENTER
            text(p,r,[10.5,9.5,9][i],False,INK if i==0 else GRAY)
        tight(self.doc.add_paragraph())
        t=frame(self.doc,1,[W/4]*4,26)
        for c,m in zip(t.rows[0].cells,self.body[1]):
            p=c.paragraphs[0]
            p.alignment=Align.CENTER
            p.paragraph_format.space_after=Pt(2)
            style_run(p.add_run(m[0].text),13,True,GOLD,"Arial")
            p=para(c,after=0)
            p.alignment=Align.CENTER
            style_run(p.add_run(m[0].tail.strip()),8,False,GRAY,"Arial")
        tight(self.doc.add_paragraph())

    def save(self,dest):
        self.begin()
        for node in self.body[2:]:
            if set((node.get("class") or "").split()) & {"first-section","start-page","full"}:
                self.section(newpage=True)
            self.render(node)
        assert self.page==14
        dest.parent.mkdir(parents=True,exist_ok=True)
        self.doc.save(dest)
        print("Saved",dest,len(self.tables),"data tables",len(self.figures),"figures")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arena",default="https://justin-diamond.github.io/JEPAfish/")
    parser.add_argument("--out",type=Path,default=OUT)
    args=parser.parse_args()
    ARENA=args.arena.rstrip("/")+"/"
    content=(WEB/"JEPAfish-Study.html").read_bytes()
    assert (FIG/"figure-source.txt").read_text() == sha256(content).hexdigest(), "Refresh study_figures.cjs"
    Paper(content).save(args.out)
