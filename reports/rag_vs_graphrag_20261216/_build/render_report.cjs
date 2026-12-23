const fs=require('fs');
const path=require('path');
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1214-906-0_26.1214.906.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
const {chromium}=require(path.join(runtime,'playwright'));
(async()=>{
 const out=path.resolve(__dirname,'..');
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',args:['--disable-gpu']});
 try{
  const page=await browser.newPage({viewport:{width:1100,height:1400}});
  await page.setContent('<!doctype html><html><head><meta charset="utf-8"></head><body><div id="report"></div></body></html>');
  await page.addScriptTag({path:path.join(__dirname,'jszip/package/dist/jszip.min.js')});
  await page.addScriptTag({path:path.join(__dirname,'package/dist/docx-preview.js')});
  const bytes=fs.readFileSync(path.join(out,'Bao_cao_so_sanh_RAG_va_GraphRAG.docx')).toString('base64');
  await page.evaluate(async b64=>{
   const bytes=Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
   await docx.renderAsync(bytes,document.getElementById('report'),null,{className:'docx',inWrapper:true,breakPages:true,ignoreWidth:false,ignoreHeight:false,ignoreLastRenderedPageBreak:false,renderHeaders:true,renderFooters:true,useBase64URL:true});
  },bytes);
  await page.addStyleTag({content:`html,body{margin:0;padding:0;background:#fff;} .docx-wrapper{padding:0!important;background:#fff!important;display:block!important;} section.docx{position:relative!important;margin:0!important;box-shadow:none!important;page-break-after:always;break-after:page;} section.docx:last-child{page-break-after:auto;break-after:auto;} @page{size:Letter;margin:0;} @media print{html,body{width:8.5in;}}`});
  await page.evaluate(()=>{
   const sections=[...document.querySelectorAll('section.docx')];
   sections.forEach((s,i)=>{
    let header=s.querySelector('header');
    if(!header){header=document.createElement('header');s.prepend(header);}
    header.style.cssText="position:absolute;top:.45in;left:1in;right:1in;text-align:right;font-family:'Times New Roman';font-size:9pt;";
    header.textContent='HR ONBOARDING AGENT — BÁO CÁO THỰC NGHIỆM';
    const f=s.querySelector('footer');
    if(f){f.innerHTML=`<p style="text-align:center;font-family:'Times New Roman';font-size:9pt;margin:0;">Trang ${i+1} / ${sections.length}</p>`;}
   });
  });
  await page.evaluate(()=>document.fonts.ready);
  const audit=await page.evaluate(()=>[...document.querySelectorAll('section.docx')].map((s,i)=>{
   const r=s.getBoundingClientRect();const a=s.querySelector('article');const ar=a?.getBoundingClientRect();
   const elements=[...a.querySelectorAll('p,tr')];const maxBottom=Math.max(...elements.map(e=>e.getBoundingClientRect().bottom));
   return {page:i+1,width:r.width,height:r.height,textLength:s.textContent.length,articleBottom:ar?.bottom-r.top,contentBottom:maxBottom-r.top,footerTop:s.querySelector('footer')?.getBoundingClientRect().top-r.top};
  }));
  fs.writeFileSync(path.join(__dirname,'layout_audit.json'),JSON.stringify(audit,null,2));
  if(audit.length!==7)throw new Error(`Expected seven pages, found ${audit.length}`);
  await page.pdf({path:path.join(out,'Bao_cao_so_sanh_RAG_va_GraphRAG.pdf'),preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false});
  fs.writeFileSync(path.join(__dirname,'rendered.html'),await page.content());
  console.log(JSON.stringify(audit));
 }finally{await browser.close();}
})();
