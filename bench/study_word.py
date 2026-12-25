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
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align, WD_TAB_ALIGNMENT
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
GUTTER = 6.5
COLUMN = (W - GUTTER) / 2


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


def para(parent, style="Normal", before=0, after=4, spacing=1.07):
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
    tw = table._tbl.tblPr.find(qn("w:tblW"))
    tw.set(qn("w:type"),"dxa")
    tw.set(qn("w:w"),str(Mm(sum(widths)).twips))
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
    rid = p.part.relate_to(urljoin(STUDY_URL,address), RT.HYPERLINK, is_external=True)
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
        assert len(self.figures)==14
        self.tables = {t:i for i,t in enumerate(self.body.xpath(".//table"))}
        assert len(self.tables)==25
        d.core_properties.author = "Justin Diamond"
        self.heading = self.body[0].find("h1")
        self.italic_title = self.heading.findtext("em", "")
        self.subtitle = self.heading.findtext("span")
        d.core_properties.title = f"{self.heading.text}{self.italic_title} — {self.subtitle}"
        d.core_properties.subject = "OpenBench round robin, evaluation, representation learning and alpha-beta search"
        section = d.sections[0]
        section.page_width, section.page_height = Mm(210),Mm(297)
        section.top_margin = Mm(17)
        section.bottom_margin = Mm(15)
        section.left_margin = section.right_margin = Mm(14)
        section.header_distance = section.footer_distance = Mm(7)
        d.settings.element.append(elem("autoHyphenation",val=1))
        d.settings.element.append(elem("consecutiveHyphenLimit",val=2))
        d.settings.element.append(elem("doNotHyphenateInCaps"))
        for name in ("Normal","Heading 1","Heading 2","Title","Caption","Header","Footer"):
            s = d.styles[name]
            s.font.name, s.font.size = "Times New Roman",Pt(11)
            s.font.color.rgb = RGBColor.from_string(INK)
            s.font.italic = False
            for prop in s.element.xpath(".//w:rFonts"):
                for attr in ("asciiTheme","hAnsiTheme","eastAsiaTheme","cstheme"):
                    prop.attrib.pop(qn("w:"+attr),None)
            for border in s.element.xpath("w:pPr/w:pBdr"):
                border.getparent().remove(border)
        hp=section.header.paragraphs[0]
        hp.style.paragraph_format.tab_stops.clear_all()
        hp.paragraph_format.tab_stops.clear_all()
        hp.paragraph_format.tab_stops.add_tab_stop(Mm(W),WD_TAB_ALIGNMENT.RIGHT)
        style_run(hp.add_run("JEPAfish"),8,True,GRAY)
        style_run(hp.add_run("\t"+self.subtitle),8,False,GRAY)
        fp=section.footer.paragraphs[0]
        fp.alignment=Align.CENTER
        for field in ("PAGE","NUMPAGES"):
            if field=="NUMPAGES":
                style_run(fp.add_run("   /   "),8,False,GRAY,"Arial")
            fp._p.append(elem("fldSimple",instr=field))

    def section(self, count=1, newpage=False):
        if self.cols==count and not newpage:
            return
        section=self.doc.add_section(WD_SECTION.NEW_PAGE if newpage else WD_SECTION.CONTINUOUS)
        tight(self.doc.paragraphs[-1])
        cols=section._sectPr.find(qn("w:cols"))
        cols.set(qn("w:num"),str(count))
        cols.set(qn("w:space"),str(Mm(GUTTER).twips))
        self.cols=count

    def grid(self,t,parent,width):
        i=self.tables[t]
        rows=t.xpath("./thead/tr|./tbody/tr")
        heat=t.get('class')=='heat'
        cols=len(rows[0])
        weights=[10]+[7.5]*12 if heat else [
            min(32,max(5,max(len(row[k].text_content().strip()) for row in rows)))
            for k in range(cols)]
        half=width<100
        size=6.8 if heat else (7.5 if half or cols>6 else 8.5)
        padding=12 if heat else 27
        tab=frame(parent,len(rows),[width*w/sum(weights) for w in weights],padding)
        tab.rows[0]._tr.get_or_add_trPr().append(elem("tblHeader"))
        for j,(tr,row) in enumerate(zip(rows,tab.rows)):
            active=(i==7 and tr[1].text_content()=="JEPAfish") or (i==8 and tr[1].text_content()=="NNUE Benchmark")
            assert len(tr)==len(weights)
            for k,(td,cell) in enumerate(zip(tr,row.cells)):
                tint=td.xpath(".//span/@style")
                bg=tint[0].split("#")[-1] if heat and tint else "F2D7AE" if active else "DDD4C6" if not j else "F5F2EE" if j%2==0 else "FFFFFF"
                cell._tc.get_or_add_tcPr().append(elem("shd",fill=bg))
                p=cell.paragraphs[0]
                p._p.get_or_add_pPr().append(elem("suppressAutoHyphens"))
                p.paragraph_format.space_after=Pt(0)
                p.paragraph_format.line_spacing=1.02
                p.paragraph_format.keep_with_next=not j
                if k and not (i in (0,6,7,8) and k==1 or i==0 and k==2):
                    p.alignment=Align.RIGHT
                if heat:
                    p.alignment=Align.CENTER
                    if td.xpath(".//span[contains(@class,'release-point')]"):
                        borders=elem("tcBorders")
                        for side in ("top","bottom","left","right"):
                            borders.append(elem(side,val="single",sz=10,color="302818"))
                        cell._tc.get_or_add_tcPr().append(borders)
                text(p,td,size,not j or active)
        tight(parent.add_paragraph())

    def pair(self, e):
        t=frame(self.doc,1,[COLUMN,GUTTER,COLUMN],0)
        for k,child in zip((0,2),e):
            c=t.cell(0,k)
            c.vertical_alignment=VA.TOP
            blank_cell(c)
            self.render(child,c,COLUMN)
            if c._tc[-1].tag!=qn("w:p"):
                tight(c.add_paragraph())
        tight(self.doc.add_paragraph())

    def board(self,e,width):
        gallery=width==COLUMN
        install="install" in e.get("class").split()
        side=32 if gallery or install else 46 if "tactic" in e.get("class") else 60
        gap=3 if gallery else 5
        table=frame(self.doc,1,[side,gap,width-side-gap],0)
        left,right=table.cell(0,0),table.cell(0,2)
        blank_cell(left)
        blank_cell(right)
        img,words=e
        pic(left,self.figures[img],side-.2,words[0].text_content())
        for item in words:
            if item.tag=="a":
                continue
            if item.tag.startswith("h"):
                title(para(right,after=1 if gallery else 3),item.text_content(),10 if gallery else 12)
            else:
                byline=item.get("class")=="byline"
                size=(8 if byline else 9) if gallery or install else (9 if byline else 11)
                p=para(right,after=1.5 if gallery else 3,spacing=1)
                text(p,item,size,byline or item.get('class')=="big",GOLD if byline else INK)
        self.links(words,right,8 if gallery else 9)
        p=self.doc.add_paragraph()
        tight(p)
        if gallery:
            p.paragraph_format.space_after=Pt(6)

    def links(self,e,parent,size=9):
        p=para(parent,after=2)
        if parent is self.doc:
            p.alignment=Align.CENTER
        for j,a in enumerate(e.findall("a")):
            if j:
                style_run(p.add_run("     "),size)
            link(p,a.text_content(),a.get("href"),size)

    def render(self,e,parent=None,width=W):
        parent=parent if parent is not None else self.doc
        tag=e.tag
        classes=(e.get("class") or "").split()
        if tag in ("h2","h3"):
            major=tag=="h2"
            p=para(parent,"Heading 1" if major else "Heading 2",before=5,after=6 if major else 2)
            if major and getattr(self,"anchor",None):
                index,key=self.anchor
                p._p.append(elem("bookmarkStart",id=index,name="sec_"+key.replace("-","_")))
                p._p.append(elem("bookmarkEnd",id=index))
                self.anchor=None
            if major and e.getparent().get("class") in ("abstract","mechanism"):
                p.alignment=Align.CENTER
            title(p,e.text_content(),(15 if width==W else 12) if major else 11.5,not major)
        elif tag in ("p","figcaption"):
            cap=tag=="figcaption" or "caption" in classes
            abstract=e.getparent().get("class")=="abstract"
            size=9.5 if cap else (10.5 if abstract else 11)
            p=para(parent,"Caption" if cap else "Normal",after=5 if cap else (2 if abstract else 4))
            p.alignment=Align.CENTER if "equation" in classes else Align.JUSTIFY
            p.paragraph_format.widow_control=True
            if "equation" in classes and width==W:
                size=9.5
            text(p,e,size,("equation" in classes),GRAY if cap else INK)
        elif tag=="table":
            self.grid(e,parent,width)
        elif "boards" in classes:
            self.board(e,width)
        elif e in self.figures:
            p=pic(parent,self.figures[e],165 if e.getparent().get("class")=="main-curve" else width,
                  e.get('aria-label') or ("How the engine makes a decision" if "diagram" in classes else "Chess engine comparison"))
            p.paragraph_format.keep_with_next=e.getparent().find("figcaption") is not None
        elif "methods" in classes:
            self.pair(e)
        elif "discussion" in classes:
            # Pair the linked Arena screenshot and its explanation, then
            # let the following text flow in regular newspaper columns.
            self.render(e[0])
            self.pair(e[1:3])
            for item in e[3:]:
                self.render(item)
        elif ("prose" in classes or "abstract" in classes) and parent is self.doc:
            children=list(e)
            if children[0].tag=="h2":
                self.render(children.pop(0))
            self.section(2)
            for item in children:
                self.render(item,width=COLUMN)
            self.section()
        elif tag=="footer" or "paper-links" in classes:
            self.links(e,parent)
        elif "snapshot" in classes:
            p=pic(parent,WEB/e[0].get("src"),width,e[0].get("alt"))
            d=p._p.xpath(".//wp:docPr")[0]
            ref=OxmlElement("a:hlinkClick")
            ref.set(qn("r:id"),p.part.relate_to(urljoin(STUDY_URL,e.get("href")),RT.HYPERLINK,is_external=True))
            d.append(ref)
        elif tag=="span":
            text(para(parent,after=1),e,8.5,True,GOLD if "JEPA" in e.text_content() else "345861")
        else:
            assert tag in ("div","section","figure"),tag
            for child in e:
                self.render(child,parent,width)

    def begin(self):
        head=self.body[0]
        t=frame(self.doc,1,[39,W-39],0)
        c=t.cell(0,0)
        blank_cell(c)
        pic(c,WEB/head[0].get("src"),38,"JEPAfish leopardfish logo")
        right=t.cell(0,1)
        blank_cell(right)
        p=para(right,"Title",after=0,spacing=1)
        p.alignment=Align.CENTER
        style_run(p.add_run(self.heading.text),27,True)
        style_run(p.add_run(self.italic_title),27,True).italic = True
        p=para(right,after=5,spacing=1)
        p.alignment=Align.CENTER
        style_run(p.add_run(self.subtitle),15,True)
        for i,r in enumerate(head[2:]):
            p=para(right,after=2)
            p.alignment=Align.CENTER
            text(p,r,[13,9.5,9][i],i==0,INK if i==0 else GRAY)
        tight(self.doc.add_paragraph())
        featured=self.body[1]
        p=para(self.doc,after=2)
        p.alignment=Align.CENTER
        style_run(p.add_run(featured.find("h2").text),14,True,INK)
        t=frame(self.doc,1,[W/4]*4,55)
        for c,m in zip(t.rows[0].cells,featured.find("div")):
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
            classes=set((node.get("class") or "").split())
            if "contents" in classes:
                self.render(node[0])
                tab=frame(self.doc,1,[W/2,W/2],18)
                for col,group in zip(tab.rows[0].cells,node[1]):
                    for j,item in enumerate(group):
                        p=col.paragraphs[0] if j==0 else para(col,after=1)
                        a=item[0]
                        ref=OxmlElement("w:hyperlink")
                        ref.set(qn("w:anchor"),"sec_"+a.get("href")[1:].replace("-","_"))
                        r=p.add_run(a.text)
                        style_run(r,9,False,GOLD,"Arial")
                        ref.append(r._r)
                        p._p.append(ref)
                continue
            if node.get("id"):
                self.anchor=(self.body.index(node),node.get("id"))
            if "best-gallery" in classes:
                self.section(newpage=True)
                self.render(node[0])
                self.render(node[1])
                self.section(2)
                for item in node[2:]:
                    self.render(item,width=COLUMN)
                self.section()
            elif classes & {"first-section","start-page","full"}:
                self.section(newpage=True)
                self.render(node)
            else:
                self.render(node)
        # The title logo accompanies the rendered diagrams.
        assert len(self.doc.inline_shapes)==len(self.figures)+1
        dest.parent.mkdir(parents=True,exist_ok=True)
        self.doc.save(dest)
        print("Saved",dest,len(self.tables),"data tables",len(self.figures),"figures")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arena",default="https://jepafish.com/")
    parser.add_argument("--out",type=Path,default=OUT)
    args=parser.parse_args()
    study=WEB/"JEPAfish-Study.html"
    STUDY_URL=args.arena.rstrip("/")+"/"+study.name
    content=study.read_bytes()
    assert (FIG/"figure-source.txt").read_text() == sha256(content).hexdigest(), "Refresh study_figures.cjs"
    Paper(content).save(args.out)
