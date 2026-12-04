from io import BytesIO
import zipfile,pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
def rows(a):
    return [{"module":name,**c} for name,m in a["modules"].items() for c in m["checks"]]
def export_excel(a):
    b=BytesIO()
    with pd.ExcelWriter(b,engine="openpyxl") as w:
        pd.DataFrame(rows(a)).to_excel(w,sheet_name="SOP Checklist",index=False)
        pd.DataFrame(a["crawl"]["pages"]).drop(columns=["links","images","aggregate_ratings","author_urls","emr_links"],errors="ignore").to_excel(w,sheet_name="Pages",index=False)
        pd.DataFrame(a["crawl"]["links"]).to_excel(w,sheet_name="Internal Links",index=False)
        pd.DataFrame(a["crawl"]["redirects"]).to_excel(w,sheet_name="Redirects",index=False)
        pd.DataFrame(a["crawl"]["homepage_variants"]).to_excel(w,sheet_name="Homepage Variants",index=False)
        pd.DataFrame([a["summary"]]).to_excel(w,sheet_name="Summary",index=False)
    return b.getvalue()
def export_csv_bundle(a):
    b=BytesIO()
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("sop-checklist.csv",pd.DataFrame(rows(a)).to_csv(index=False))
        z.writestr("pages.csv",pd.DataFrame(a["crawl"]["pages"]).drop(columns=["links","images","aggregate_ratings","author_urls","emr_links"],errors="ignore").to_csv(index=False))
        z.writestr("internal-links.csv",pd.DataFrame(a["crawl"]["links"]).to_csv(index=False))
        z.writestr("redirects.csv",pd.DataFrame(a["crawl"]["redirects"]).to_csv(index=False))
    return b.getvalue()
def export_pdf(a):
    b=BytesIO();doc=SimpleDocTemplate(b,pagesize=A4,leftMargin=28,rightMargin=28,topMargin=30,bottomMargin=30);s=getSampleStyleSheet()
    story=[Paragraph("December Technical SEO Audit",s["Title"]),Paragraph(a.get("site",""),s["Normal"]),Spacer(1,10)]
    su=a["summary"];data=[["Audit status",su["overall_status"]],["Pages crawled",str(len(a["crawl"]["pages"]))],
      ["Pass",str(su["pass"])],["Fail",str(su["fail"])],["Manual review",str(su["manual"])]]
    t=Table(data,colWidths=[150,340]);t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),.4,colors.grey),("PADDING",(0,0),(-1,-1),5)]));story.append(t)
    for name,m in a["modules"].items():
        story += [Spacer(1,10),Paragraph(name+" — "+m["status"],s["Heading2"])]
        data=[["Status","Check","Details"]]+[[c["status"],c["check"],c["detail"][:240]] for c in m["checks"]]
        t=Table(data,colWidths=[75,155,260],repeatRows=1)
        t.setStyle(TableStyle([("GRID",(0,0),(-1,-1),.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),7),("VALIGN",(0,0),(-1,-1),"TOP"),("PADDING",(0,0),(-1,-1),4)]))
        story.append(t)
    story.append(Paragraph("Manual checks require authorized account access and evidence. Crawl results depend on URL discovery, crawl limits, robots rules and JavaScript rendering.",s["Italic"]))
    doc.build(story);return b.getvalue()
