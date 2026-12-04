import streamlit as st
import pandas as pd, json
from urllib.parse import urlparse
from seo_audit.crawler import run_crawl
from seo_audit.audit import run_automated_audits, merge_manual_checks
from seo_audit.storage import save_audit, load_history, load_audit
from seo_audit.reports import export_excel, export_pdf, export_csv_bundle

st.set_page_config(page_title="December Technical SEO Audit", page_icon="🧭", layout="wide")
st.title("December Technical SEO Audit")
st.caption("Nine-module audit application based on your December Team SOP.")
with st.sidebar:
    st.header("Audit setup")
    site=st.text_input("Website URL",placeholder="https://example.com")
    max_pages=st.number_input("Maximum pages",1,10000,500,50)
    concurrency=st.slider("Concurrent requests",1,3,2)
    timeout=st.slider("Request timeout (seconds)",5,60,25)
    render_js=st.checkbox("Render JavaScript with Playwright (optional)",False)
    service_patterns=st.text_input("Service URL patterns", "/services/,/treatments/")
    blog_patterns=st.text_input("Blog URL patterns", "/blog/,/blogs/,/resources/")
    emr_domains=st.text_input("EMR domains",placeholder="boulevard.io,janeapp.com,vagaro.com")
    run=st.button("Run technical crawl",type="primary",use_container_width=True)
st.info("GSC, GBP, SE Ranking, GTM and GA4 checks require authorized account access or human verification. They remain Manual review until evidence is supplied.")
if run:
    u=site.strip()
    if not u: st.error("Enter a website URL."); st.stop()
    if "://" not in u: u="https://"+u
    p=urlparse(u)
    if p.scheme not in ("http","https") or not p.netloc: st.error("Enter a valid HTTP/HTTPS URL."); st.stop()
    progress=st.progress(0); status=st.empty()
    try:
        def cb(done,total,msg):
            progress.progress(min(done/max(total,1),1.0)); status.caption(msg)
        crawl=run_crawl(u,int(max_pages),int(concurrency),int(timeout),render_js,
            [x.strip() for x in service_patterns.split(",") if x.strip()],
            [x.strip() for x in blog_patterns.split(",") if x.strip()],
            [x.strip().lower() for x in emr_domains.split(",") if x.strip()],cb)
        audit=run_automated_audits(crawl); audit.update({"site":u,"crawl":crawl,"manual_inputs":{},"evidence_notes":""})
        st.session_state.audit=audit; st.session_state.audit_id=save_audit(u,audit)
        status.success(f"Crawl finished: {len(crawl['pages'])} pages analyzed.")
    except Exception as e: st.exception(e)

audit=st.session_state.get("audit")
if audit:
    s=audit["summary"]; crawl=audit["crawl"]
    st.divider(); st.subheader("Audit status")
    a,b,c,d,e=st.columns(5)
    a.metric("Pages crawled",len(crawl["pages"])); b.metric("Pass",s["pass"])
    c.metric("Fail",s["fail"]); d.metric("Manual review",s["manual"]); e.metric("Not checked",s["not_checked"])
    if not crawl["pages"]: st.error("Crawl failed: zero pages analyzed. No score is issued.")
    else: st.caption(f"Audit ID: {st.session_state.get('audit_id')} · {s['overall_status']} · {crawl['crawled_at']}")
    tabs=st.tabs(["Nine modules","Crawl data","Manual verification","Evidence & exports","Audit history"])
    with tabs[0]:
        for name,mod in audit["modules"].items():
            with st.expander(f"{name} — {mod['status']} ({len(mod['checks'])} checks)"):
                st.dataframe(pd.DataFrame(mod["checks"]),use_container_width=True,hide_index=True)
    with tabs[1]:
        pages=crawl["pages"]
        if pages:
            cols=["url","status","final_url","title","title_length","meta_description","canonical","indexable",
                  "h1_count","word_count","internal_inlinks","internal_outlinks","image_count","images_missing_alt",
                  "schema_types","is_service","is_blog"]
            st.dataframe(pd.DataFrame(pages)[[x for x in cols if x in pages[0]]],use_container_width=True,hide_index=True)
        st.subheader("Redirects"); st.dataframe(pd.DataFrame(crawl["redirects"]),use_container_width=True,hide_index=True)
        st.subheader("Sitemap orphan candidates"); st.dataframe(pd.DataFrame({"URL":crawl["orphan_candidates"]}),use_container_width=True)
        st.subheader("Homepage variants"); st.dataframe(pd.DataFrame(crawl["homepage_variants"]),use_container_width=True,hide_index=True)
    with tabs[2]:
        st.write("Use this section for checks requiring GSC, GBP, GA4, GTM or EMR access.")
        manual={}
        left,right=st.columns(2)
        with left:
            st.markdown("**7. GBP / NAP**")
            manual["gbp_name"]=st.text_input("GBP business name")
            manual["gbp_address"]=st.text_input("GBP address")
            manual["gbp_phone"]=st.text_input("GBP phone")
            manual["gbp_rating"]=st.text_input("GBP rating")
            manual["gbp_review_count"]=st.text_input("GBP review count")
            manual["gbp_checked_date"]=st.date_input("GBP audit date").isoformat()
            manual["nap_manual_pass"]=st.checkbox("I verified website NAP and schema against GBP")
            st.markdown("**5. GSC 404s**")
            manual["gsc_404_reviewed"]=st.checkbox("Reviewed GSC Pages > Not found (404)")
            manual["gsc_404_notes"]=st.text_area("GSC 404 URLs and fix / intentional notes")
            st.markdown("**8. EMR**")
            manual["emr_domain"]=st.text_input("Confirmed EMR domain")
            manual["emr_cross_domain"]=st.checkbox("EMR domain is configured in GA4 cross-domain settings")
            manual["emr_ga4_id"]=st.checkbox("GA4 measurement ID inside EMR matches website property")
        with right:
            st.markdown("**9. GA4 / GTM verification**")
            ga_items=["GA4 tag fires once per page","Booking click event appears in DebugView",
              "Phone click event appears in DebugView","Form submit event appears in DebugView",
              "Email click event appears in DebugView","Booking marked as key event","Phone marked as key event",
              "Form marked as key event","Key events show non-zero counts in last 7 days",
              "Unassigned traffic from EMR redirect is under 5%"]
            for i,item in enumerate(ga_items): manual[f"ga4_{i}"]=st.checkbox(item)
            manual["ga4_evidence"]=st.text_area("GA4 / GTM evidence notes")
        if st.button("Save manual verification"):
            audit=merge_manual_checks(audit,manual); st.session_state.audit=audit
            st.session_state.audit_id=save_audit(audit["site"],audit); st.success("Saved."); st.rerun()
    with tabs[3]:
        audit["evidence_notes"]=st.text_area("Evidence links, screenshots, exports and ticket references",audit.get("evidence_notes",""))
        if st.button("Save evidence notes"):
            st.session_state.audit_id=save_audit(audit["site"],audit); st.success("Evidence saved.")
        st.download_button("Download Excel workbook",export_excel(audit),"technical-seo-audit.xlsx",
          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.download_button("Download PDF report",export_pdf(audit),"technical-seo-audit.pdf","application/pdf")
        st.download_button("Download CSV bundle",export_csv_bundle(audit),"technical-seo-csvs.zip","application/zip")
        st.download_button("Download JSON",json.dumps(audit,indent=2,default=str),"technical-seo-audit.json","application/json")
    with tabs[4]:
        hist=load_history()
        if hist:
            st.dataframe(pd.DataFrame(hist),use_container_width=True,hide_index=True)
            chosen=st.selectbox("Load audit ID",[x["audit_id"] for x in hist])
            if st.button("Load selected audit"):
                old=load_audit(chosen)
                if old: st.session_state.audit=old; st.session_state.audit_id=chosen; st.rerun()
        else: st.caption("No saved audits.")
st.caption("Crawl only authorized sites. Crawl settings are conservative; Streamlit Cloud storage may not persist across restarts.")
