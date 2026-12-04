import re
def mk(status,name,detail,urls="",evidence="",recommendation=""):
    return {"status":status,"check":name,"detail":detail,"affected_urls":urls,"evidence":evidence,"recommendation":recommendation}
def state(checks):
    if any(x["status"]=="Fail" for x in checks):return "Fail"
    if any(x["status"]=="Manual review" for x in checks):return "Manual review"
    return "Pass" if checks and all(x["status"]=="Pass" for x in checks) else "Not checked"
def run_automated_audits(c):
    pages=c["pages"]; links=c["links"]; by={p["url"]:p for p in pages}; mods={}
    # 1 Internal links
    checks=[]
    broken=[l for l in links if l["target"] in by and by[l["target"]]["status"]>=400]
    redirs=[l for l in links if l["target"] in by and 300<=by[l["target"]]["status"]<400]
    checks += [mk("Fail" if broken else "Pass","No internal links to 4xx pages",f"{len(broken)} internal links target crawled 4xx URLs.",", ".join(sorted({x["target"] for x in broken})),recommendation="Update links to the final working URL or restore the intended page."),
      mk("Fail" if redirs else "Pass","No internal links pointing at redirects",f"{len(redirs)} internal links target crawled redirects.",", ".join(sorted({x["target"] for x in redirs})),recommendation="Update links to point directly to the final 200 URL."),
      mk("Fail" if c["orphan_candidates"] else ("Pass" if c["sitemap_urls"] else "Manual review"),"No orphan pages",f"{len(c['orphan_candidates'])} sitemap URLs were not discovered by internal crawling.",", ".join(c["orphan_candidates"][:100]),"Sitemap versus crawl comparison","Add at least one internal link to every service and blog page; manually verify candidates affected by crawl limits/robots."),
    ]
    services=[p for p in pages if p["is_service"]]; blogs=[p for p in pages if p["is_blog"]]
    low=[p for p in services if p["internal_inlinks"]<3]
    checks.append(mk("Fail" if low else ("Pass" if services else "Manual review"),"Service pages have 3+ inlinks",f"{len(low)} of {len(services)} detected service pages have fewer than 3 inlinks.",", ".join(p["url"] for p in low),recommendation="Add links from menu or hub pages; confirm service URL patterns."))
    no_service=[]
    service_urls=[p["url"].rstrip("/") for p in services]
    for p in blogs:
        targets=[l["target"].rstrip("/") for l in p["links"] if l["internal"]]
        if not any(s in targets for s in service_urls):no_service.append(p["url"])
    checks.append(mk("Fail" if no_service else ("Pass" if blogs and services else "Manual review"),"Blogs link to related service page",f"{len(no_service)} detected blogs do not link to a detected service page.",", ".join(no_service),recommendation="Add a relevant service-page link; manually spot-check the top 10 blogs by traffic."))
    mods["1. Internal links"]={"status":state(checks),"checks":checks}
    # 2 Schema
    product=[p for p in pages if p["product_schema"]]; duplicates=[p for p in pages if p["aggregate_rating_count"]>1]
    checks=[mk("Fail" if product else "Pass","No Product schema on any page",f"{len(product)} pages contain Product schema.",", ".join(p["url"] for p in product),recommendation="Remove Product schema from all pages."),
      mk("Fail" if duplicates else "Pass","Only one AggregateRating per page",f"{len(duplicates)} pages contain multiple AggregateRating blocks.",", ".join(p["url"] for p in duplicates),recommendation="Remove duplicate rating blocks from plugins or themes."),
      mk("Manual review","AggregateRating nested in LocalBusiness / MedicalBusiness","Presence is extracted; correct nesting and Google rich-result validation need validator review.",recommendation="Test homepage in Google Rich Results Test."),
      mk("Manual review","ratingValue and reviewCount match live GBP","Requires GBP values on the audit date.",recommendation="Compare schema values exactly against GBP."),
      mk("Manual review","Schema validates on each page type","Validate homepage, one service page, one blog and contact page.",recommendation="Use Schema.org Validator / Rich Results Test and save evidence.")]
    mods["2. Schema"]={"status":state(checks),"checks":checks}
    # 3 Blogs
    no_schema=[p for p in blogs if not p["has_article_author_schema"]];no_byline=[p for p in blogs if not p["has_author_byline"]]
    no_toc=[p for p in blogs if p["word_count"]>800 and not p["has_toc"]]
    authors=sorted({u for p in blogs for u in p["author_urls"]})
    checks=[mk("Fail" if no_schema else ("Pass" if blogs else "Manual review"),"Article / BlogPosting author Person with name and URL",f"{len(no_schema)} of {len(blogs)} blogs missing recognized author schema.",", ".join(p["url"] for p in no_schema),recommendation="Add Person author with name and URL."),
      mk("Fail" if no_byline else ("Pass" if blogs else "Manual review"),"Visible author byline",f"{len(no_byline)} blogs missing a recognized author byline.",", ".join(p["url"] for p in no_byline),recommendation="Add a visible author byline; custom theme selectors may need configuration."),
      mk("Fail" if no_toc else ("Pass" if blogs else "Manual review"),"TOC on blogs over 800 words",f"{len(no_toc)} blogs over 800 words lack a recognized TOC.",", ".join(p["url"] for p in no_toc),recommendation="Add a table of contents to every blog over 800 words."),
      mk("Manual review","Author page exists and is indexable",f"{len(authors)} author URLs discovered; verify each returns 200 and is indexable.",", ".join(authors),recommendation="Open author URLs and verify HTTP 200 and no noindex.")]
    mods["3. Blogs: author & TOC"]={"status":state(checks),"checks":checks}
    # 4 Redirects
    chains=[r for r in c["redirects"] if r["hops"]>1];loops=[r for r in c["redirects"] if r["loop"]]
    temp=[r for r in c["redirects"] if any(h["status"]==302 for h in r["chain"])]
    badv=[v for v in c["homepage_variants"] if v["status"]==0 or v["hops"]>1]
    checks=[mk("Fail" if chains else "Pass","No redirect chains",f"{len(chains)} URLs have more than one redirect hop.",", ".join(r["requested_url"] for r in chains),recommendation="Make each redirect a single 301 hop."),
      mk("Fail" if loops else "Pass","No redirect loops",f"{len(loops)} redirect loops detected.",", ".join(r["requested_url"] for r in loops),recommendation="Correct redirect rules to remove loops."),
      mk("Manual review" if temp else "Pass","No 302s where move is permanent",f"{len(temp)} redirect paths include a 302.",", ".join(r["requested_url"] for r in temp),recommendation="Review each 302 and change permanent moves to 301."),
      mk("Fail" if badv else "Pass","HTTP, www and trailing-slash variants resolve in one hop",f"{len(badv)} homepage variants failed or used more than one hop.",", ".join(v["variant"] for v in badv),str(c["homepage_variants"]), "Resolve all variants to canonical URL in one hop.")]
    mods["4. Redirects"]={"status":state(checks),"checks":checks}
    # 5 3xx / 4xx
    errors=[p for p in pages if p["status"]>=400]
    sitemap_bad=[u for u in c["sitemap_urls"] if u in by and by[u]["status"]!=200]
    checks=[mk("Fail" if errors else "Pass","No internal 4xx pages",f"{len(errors)} crawled pages returned 4xx or request failure.",", ".join(p["url"] for p in errors),recommendation="Fix or redirect to closest relevant live page."),
      mk("Manual review","GSC 404s redirected or confirmed intentional","Review Google Search Console Pages > Not found (404).",recommendation="Record each GSC 404 as fixed, redirected or intentional."),
      mk("Fail" if sitemap_bad else ("Pass" if c["sitemap_urls"] else "Manual review"),"No 3xx URLs in XML sitemap",f"{len(sitemap_bad)} sitemap URLs returned non-200 status.",", ".join(sitemap_bad),recommendation="Sitemap should list final 200 URLs only."),
      mk("Manual review","Broken external links",f"{sum(not l['internal'] for p in pages for l in p['links'])} external links found; destination status not checked in this build.",recommendation="Remove or replace broken external links."),
      mk("Manual review","SE Ranking audit errors cleared","Requires SE Ranking Website Audit export/access.",recommendation="Clear all critical errors in SE Ranking.")]
    mods["5. 3xx and 4xx errors"]={"status":state(checks),"checks":checks}
    # 6 Images
    missing=[]; filename=[]
    for p in pages:
        for im in p["images"]:
            if not im["has_alt"]:missing.append((p["url"],im["src"]))
            elif re.fullmatch(r"(img|dsc|pxl|image)[-_ ]?\d+.*",im["alt"].strip(),re.I):filename.append((p["url"],im["alt"]))
    checks=[mk("Fail" if missing else "Pass","Every content image has alt text",f"{len(missing)} images lack alt text.",", ".join(f"{u} -> {src}" for u,src in missing[:100]),recommendation="Add meaningful alt to informative images; decorative images may use empty alt."),
      mk("Manual review","Alt text is descriptive, not a file name",f"{len(filename)} likely filename-style alt values; human review needed for descriptive quality.",", ".join(f"{u} -> {a}" for u,a in filename[:100]),recommendation="Spot-check for file names and keyword stuffing.")]
    mods["6. Image alt text"]={"status":state(checks),"checks":checks}
    # 7 NAP
    checks=[mk("Manual review","Business name, address and phone match GBP","Compare website header/footer against live GBP.",recommendation="Character-for-character match, including Suite/St vs Street."),
      mk("Manual review","Contact page and every location page match GBP","Compare each contact/location page with its corresponding GBP.",recommendation="Confirm name, address and phone for every location."),
      mk("Manual review","Schema address and telephone match","Compare schema values against GBP.",recommendation="Ensure schema address and telephone match GBP."),
      mk("Manual review","Phone number is click-to-call","Requires mobile click test.",recommendation="Verify phone uses tel: and works on mobile.")]
    mods["7. NAP matches GBP"]={"status":state(checks),"checks":checks}
    # 8 Booking
    service=[p for p in pages if p["is_service"]];missing_booking=[p for p in service if not p["emr_links"]]
    emr=[l["target"] for p in pages for l in p["emr_links"]]
    checks=[mk("Fail" if missing_booking else ("Pass" if service and emr_domains else "Manual review"),"Booking button on every service page and header",f"{len(missing_booking)} of {len(service)} detected service pages lack a link to configured EMR domain.",", ".join(p["url"] for p in missing_booking),recommendation="Add booking buttons to every service page and header; set EMR domain."),
      mk("Manual review","Each booking button opens correct EMR page or overlay",f"{len(emr)} EMR links found; click testing required.",", ".join(emr[:100]),recommendation="Click-test homepage, three service pages and mobile menu."),
      mk("Manual review","Cross-domain tracking configured for EMR","Requires GA4 Admin > Data streams > Configure your domains.",recommendation="Confirm EMR domain is listed."),
      mk("Manual review","GA4 measurement ID inside EMR matches website property","Requires EMR settings access, where supported.",recommendation="Compare EMR and website measurement IDs.")]
    mods["8. Booking buttons / EMR"]={"status":state(checks),"checks":checks}
    # 9 GA4
    ga=[("GA4 tag fires once on every page","Confirm one page_view per page and no duplicate tags."),
      ("Booking click event","Verify in GA4 DebugView."),("Phone click event","Verify in GA4 DebugView."),
      ("Form submit event","Verify in GA4 DebugView."),("Email click event","Verify in GA4 DebugView."),
      ("Key events marked","Booking, phone and form marked as key events."),
      ("Key events show in reports","Non-zero counts in last 7 days."),
      ("Unassigned under 5% from EMR redirect","Check Traffic acquisition; Unassigned under 5% of sessions.")]
    mods["9. GA4 events and key events"]={"status":"Manual review","checks":[mk("Manual review",n,d,recommendation="Record GTM Preview or GA4 evidence.") for n,d in ga]}
    allc=[x for m in mods.values() for x in m["checks"]]
    summary={"pass":sum(x["status"]=="Pass" for x in allc),"fail":sum(x["status"]=="Fail" for x in allc),
      "manual":sum(x["status"]=="Manual review" for x in allc),"not_checked":sum(x["status"]=="Not checked" for x in allc),"total":len(allc)}
    summary["overall_status"]="Crawl failed" if not pages else ("Complete" if summary["fail"]==0 and summary["manual"]==0 else "Action required")
    return {"modules":mods,"summary":summary}
def merge_manual_checks(audit,manual):
    audit["manual_inputs"]=manual
    if manual.get("nap_manual_pass"):
        for c in audit["modules"]["7. NAP matches GBP"]["checks"]:
            c["status"]="Pass";c["evidence"]="User confirmed against GBP on "+manual.get("gbp_checked_date","")
    if manual.get("gsc_404_reviewed"):
        c=audit["modules"]["5. 3xx and 4xx errors"]["checks"][1]
        c["status"]="Pass" if manual.get("gsc_404_notes","").strip() else "Manual review";c["evidence"]=manual.get("gsc_404_notes","")
    ga_keys=[k for k in manual if k.startswith("ga4_") and k!="ga4_evidence"]
    if ga_keys and all(manual[k] for k in ga_keys):
        for c in audit["modules"]["9. GA4 events and key events"]["checks"]:
            c["status"]="Pass";c["evidence"]=manual.get("ga4_evidence","User confirmed")
    for idx,key in [(2,"emr_cross_domain"),(3,"emr_ga4_id")]:
        if manual.get(key):
            c=audit["modules"]["8. Booking buttons / EMR"]["checks"][idx]
            c["status"]="Pass";c["evidence"]="User confirmed: "+manual.get("emr_domain","")
    allc=[x for m in audit["modules"].values() for x in m["checks"]]
    s=audit["summary"]
    s.update({"pass":sum(x["status"]=="Pass" for x in allc),"fail":sum(x["status"]=="Fail" for x in allc),
      "manual":sum(x["status"]=="Manual review" for x in allc),"not_checked":sum(x["status"]=="Not checked" for x in allc)})
    s["overall_status"]="Crawl failed" if not audit["crawl"]["pages"] else ("Complete" if s["fail"]==0 and s["manual"]==0 else "Action required")
    return audit
