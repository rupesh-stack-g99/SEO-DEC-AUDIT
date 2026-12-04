import re,time,json,hashlib
from collections import deque,defaultdict
from urllib.parse import urljoin,urlparse,urldefrag,urlunparse
from urllib.robotparser import RobotFileParser
from concurrent.futures import ThreadPoolExecutor,as_completed
import requests
from bs4 import BeautifulSoup
UA="DecemberTechnicalSEOAudit/1.0"

def clean_url(url):
    url,_=urldefrag(url.strip()); p=urlparse(url)
    if p.scheme not in ("http","https") or not p.netloc: return None
    return urlunparse((p.scheme.lower(),p.netloc.lower(),p.path or "/", "",p.query,""))
def same_host(a,b): return urlparse(a).netloc.lower()==urlparse(b).netloc.lower()
def get_robots(base,session,timeout):
    rp=RobotFileParser()
    try:
        r=session.get(urljoin(base,"/robots.txt"),timeout=timeout,headers={"User-Agent":UA})
        rp.parse(r.text.splitlines() if r.ok else [])
    except Exception: rp.parse([])
    return rp
def parse_sitemap(url,session,timeout,depth=0):
    if depth>3:return []
    try:
        r=session.get(url,timeout=timeout,headers={"User-Agent":UA})
        if not r.ok:return []
        soup=BeautifulSoup(r.content,"xml"); locs=[x.get_text(strip=True) for x in soup.find_all("loc")]
        out=[]
        for loc in locs:
            if loc.lower().endswith(".xml"):out.extend(parse_sitemap(loc,session,timeout,depth+1))
            else:out.append(loc)
        return out
    except Exception:return []
def discover_sitemaps(base,session,timeout):
    sources=[]
    try:
        r=session.get(urljoin(base,"/robots.txt"),timeout=timeout,headers={"User-Agent":UA})
        if r.ok:sources=[x.split(":",1)[1].strip() for x in r.text.splitlines() if x.lower().startswith("sitemap:")]
    except Exception:pass
    if not sources:sources=[urljoin(base,"/sitemap.xml"),urljoin(base,"/sitemap_index.xml")]
    return list(dict.fromkeys(clean_url(x) for sm in sources for x in parse_sitemap(sm,session,timeout) if clean_url(x)))
def fetch(url,timeout,render_js):
    t=time.time()
    try:
        if render_js:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True); page=browser.new_page(user_agent=UA)
                response=page.goto(url,wait_until="domcontentloaded",timeout=timeout*1000)
                html=page.content(); status=response.status if response else 0; final=page.url; headers={}
                browser.close()
            chain=[]
        else:
            r=requests.get(url,timeout=timeout,allow_redirects=True,headers={"User-Agent":UA})
            html=r.text if "html" in r.headers.get("Content-Type","").lower() else ""
            status=r.status_code; final=r.url; headers=dict(r.headers)
            chain=[{"url":h.url,"status":h.status_code,"location":h.headers.get("Location","")} for h in r.history]
        return {"url":url,"final_url":final,"status":status,"html":html,"headers":headers,"chain":chain,
                "elapsed":round(time.time()-t,2),"error":""}
    except Exception as e:
        return {"url":url,"final_url":url,"status":0,"html":"","headers":{},"chain":[],
                "elapsed":round(time.time()-t,2),"error":str(e)}
def extract(item,root_host,service_patterns,blog_patterns,emr_domains):
    soup=BeautifulSoup(item["html"] or "","html.parser")
    title=soup.title.get_text(" ",strip=True) if soup.title else ""
    desc=soup.find("meta",attrs={"name":re.compile("^description$",re.I)})
    canon=soup.find("link",rel=lambda x:x and "canonical" in x)
    robots=soup.find("meta",attrs={"name":re.compile("^robots$",re.I)})
    h1=[x.get_text(" ",strip=True) for x in soup.find_all("h1")]
    text_soup=BeautifulSoup(str(soup),"html.parser")
    for tag in text_soup(["script","style","noscript","svg"]):tag.decompose()
    words=re.findall(r"\\b[\\w'-]+\\b",text_soup.get_text(" ",strip=True))
    imgs=[]
    for im in soup.find_all("img"):
        alt=im.get("alt") if im.has_attr("alt") else None
        imgs.append({"src":urljoin(item["final_url"],im.get("src","")),"alt":alt,
                     "has_alt":bool(alt and alt.strip()),"title":im.get("title","")})
    links=[]
    for a in soup.find_all("a",href=True):
        href=a.get("href","").strip()
        if not href or href.startswith(("javascript:","#")):continue
        target=clean_url(urljoin(item["final_url"],href))
        if target:links.append({"source":item["url"],"target":target,"internal":same_host(target,root_host),
                                "anchor":a.get_text(" ",strip=True)[:200]})
    types=[]; ratings=[]; article_author=False
    def walk(o,path="$"):
        nonlocal article_author
        if isinstance(o,dict):
            typ=o.get("@type",[]); ty=[typ] if isinstance(typ,str) else typ
            types.extend(ty)
            if "AggregateRating" in ty:ratings.append({"path":path,"ratingValue":o.get("ratingValue"),
                 "reviewCount":o.get("reviewCount") or o.get("ratingCount")})
            if any(x in ty for x in ("Article","BlogPosting","NewsArticle")):
                author=o.get("author",[]); author=author if isinstance(author,list) else [author]
                if any(isinstance(a,dict) and a.get("@type")=="Person" and a.get("name") and (a.get("url") or a.get("@id")) for a in author):
                    article_author=True
            for k,v in o.items():walk(v,path+"."+k)
        elif isinstance(o,list):
            for i,v in enumerate(o):walk(v,f"{path}[{i}]")
    for sc in soup.find_all("script",attrs={"type":re.compile("application/ld\\+json",re.I)}):
        try:walk(json.loads(sc.string or sc.get_text()))
        except Exception:types.append("INVALID_JSON_LD")
    path=urlparse(item["url"]).path.lower()
    is_service=any(x.lower() in path for x in service_patterns)
    is_blog=any(x.lower() in path for x in blog_patterns)
    emr=[l for l in links if any(d in urlparse(l["target"]).netloc.lower() for d in emr_domains)]
    byline=bool(soup.select('[rel="author"],.author,.byline,[class*="author"],[itemprop="author"]'))
    toc=bool(soup.select("#ez-toc-container,.ez-toc-container,.rank-math-toc,[class*='table-of-contents'],[id*='toc']"))
    authors=[clean_url(urljoin(item["final_url"],a.get("href"))) for a in soup.select('a[rel="author"],a[href*="author"]')]
    return {"url":item["url"],"final_url":item["final_url"],"status":item["status"],"error":item["error"],
      "response_time_sec":item["elapsed"],"title":title,"title_length":len(title),
      "meta_description":desc.get("content","").strip() if desc else "",
      "canonical":urljoin(item["final_url"],canon.get("href","")) if canon else "",
      "meta_robots":robots.get("content","") if robots else "","x_robots_tag":item["headers"].get("X-Robots-Tag",""),
      "indexable":"noindex" not in ((robots.get("content","") if robots else "")+" "+item["headers"].get("X-Robots-Tag","")).lower() and item["status"]<400,
      "h1":" | ".join(h1),"h1_count":len(h1),"word_count":len(words),"images":imgs,
      "image_count":len(imgs),"images_missing_alt":sum(not x["has_alt"] for x in imgs),"links":links,
      "internal_inlinks":0,"internal_outlinks":sum(x["internal"] for x in links),
      "schema_types":sorted(set(types)),"product_schema":"Product" in types,
      "aggregate_ratings":ratings,"aggregate_rating_count":len(ratings),
      "has_author_byline":byline,"has_article_author_schema":article_author,"has_toc":toc,
      "author_urls":[x for x in authors if x],"is_service":is_service,"is_blog":is_blog,"emr_links":emr}
def run_crawl(start_url,max_pages=500,concurrency=2,timeout=25,render_js=True,
              service_patterns=None,blog_patterns=None,emr_domains=None,progress_callback=None):
    service_patterns=service_patterns or ["/services/"];blog_patterns=blog_patterns or ["/blog/"];emr_domains=emr_domains or []
    start=clean_url(start_url); session=requests.Session(); host=urlparse(start).netloc.lower()
    rp=get_robots(start,session,timeout); sitemap=discover_sitemaps(start,session,timeout)
    queue=deque([start]+[u for u in sitemap if same_host(u,start)]);seen=set(queue)
    pages=[];redirects=[];links=[];fetched=set()
    while queue and len(pages)<max_pages:
        batch=[]
        while queue and len(batch)<concurrency and len(pages)+len(batch)<max_pages:batch.append(queue.popleft())
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures=[pool.submit(fetch,u,timeout,render_js) for u in batch]
            results=[f.result() for f in as_completed(futures)]
        for item in results:
            fetched.add(item["url"])
            if item["chain"]:redirects.append({"requested_url":item["url"],"final_url":item["final_url"],
                "hops":len(item["chain"]),"chain":item["chain"],"loop":item["final_url"]==item["url"]})
            page=extract(item,host,service_patterns,blog_patterns,emr_domains);pages.append(page)
            for l in page["links"]:
                if l["internal"]:
                    links.append(l);u=l["target"]
                    if u not in seen and len(seen)<max_pages*10:
                        try:allowed=rp.can_fetch(UA,u)
                        except Exception:allowed=True
                        if allowed:seen.add(u);queue.append(u)
            if progress_callback:progress_callback(len(pages),max_pages,"Crawled "+item["url"])
        time.sleep(.1)
    incoming=defaultdict(int)
    for l in links:incoming[l["target"]]+=1
    for p in pages:p["internal_inlinks"]=incoming[p["url"]]
    orphan=sorted(set(sitemap)-fetched)
    base=urlparse(start);bare=base.netloc[4:] if base.netloc.startswith("www.") else base.netloc
    variants=[f"http://{bare}/",f"https://{bare}/",f"http://www.{bare}/",f"https://www.{bare}/"]
    variant_results=[]
    for u in dict.fromkeys(variants):
        try:
            r=requests.get(u,timeout=timeout,allow_redirects=True,headers={"User-Agent":UA})
            variant_results.append({"variant":u,"status":r.status_code,"final_url":r.url,"hops":len(r.history)})
        except Exception as e:variant_results.append({"variant":u,"status":0,"final_url":"","hops":0,"error":str(e)})
    return {"start_url":start,"crawled_at":time.strftime("%Y-%m-%d %H:%M:%S UTC",time.gmtime()),
      "pages":pages,"links":links,"redirects":redirects,"sitemap_urls":sitemap,
      "orphan_candidates":orphan,"homepage_variants":variant_results,"crawl_limit":max_pages}
