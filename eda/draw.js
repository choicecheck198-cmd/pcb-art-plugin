const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== identity.uuid) throw Error('当前工程已切换，已停止写入。');
const existing = Boolean(identity.session);
const tab = existing ? identity.tab : await eda.dmt_EditorControl.openDocument(identity.pcb);
if (!existing) await eda.dmt_EditorControl.activateDocument(tab);
if (!await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('PCB 标签尚未就绪。');
const L = EPCB_LayerId;
const mm = n => n / .0254;
const edge = mm(geometry.boardMm);
async function checkTab() {
  if (!existing) return;
  const current = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  if (current?.tabId !== tab || current.parentProjectUuid !== identity.uuid ||
      current.documentType !== EDMT_EditorDocumentType.PCB) throw Error('当前 PCB 已切换，已停止写入。');
}
await checkTab();
let offsetX = 0, offsetY = 0;
const outlines = existing ? await eda.pcb_PrimitivePolyline.getAll(undefined,L.BOARD_OUTLINE) : [];
const originalId = outlines[0]?.getState_PrimitiveId() || null;
if (existing && originalId !== identity.outlineId) throw Error('当前板框已变化，请刷新目标。');
if (geometry.outlineMm && originalId && !identity.replaceOutline) {
  throw Error('当前 PCB 已有板框，请确认替换后再导入。');
}
if (existing && ((await eda.pcb_PrimitiveLine.getAll(undefined,L.BOARD_OUTLINE)).length ||
    (await eda.pcb_PrimitiveArc.getAll(undefined,L.BOARD_OUTLINE)).length || outlines.length > 1)) {
  throw Error('当前板框由多段图形组成，请使用单个矩形板框。');
}
if (outlines.length) {
  let path = outlines[0].getState_Polygon().getSource();
  if (path[0] === 'R' && path.length === 7 && path[5] === 0 && path[6] === 0) {
    const [,x,y,w,h] = path;
    path = [x,y,'L',x+w,y,x+w,y-h,x,y-h,x,y];
  }
  const points = path.filter(n=>typeof n==='number');
  const xs = points.filter((_,i)=>i%2===0), ys = points.filter((_,i)=>i%2===1);
  const left = Math.min(...xs), bottom = Math.min(...ys);
  const right = Math.max(...xs), top = Math.max(...ys);
  if (path.length !== 11 || path[2] !== 'L' || points.length !== 10 ||
      xs[0] !== xs[4] || ys[0] !== ys[4] ||
      new Set(xs.slice(0,4).map((x,i)=>x+','+ys[i])).size !== 4 ||
      xs.some(x=>x!==left && x!==right) || ys.some(y=>y!==bottom && y!==top) ||
      xs.slice(0,4).some((x,i)=>x!==xs[i+1] && ys[i]!==ys[i+1])) {
    throw Error('当前板框不是矩形，已停止导入。');
  }
  if (right-left < edge-.001 || top-bottom < edge-.001) throw Error('板框不足 100 × 100 mm。');
  offsetX = (left+right-edge)/2;
  offsetY = (bottom+top-edge)/2;
}
const created = [];
let outlineId;
let previousOutline;
const stats = {};
let outline;
if (geometry.outlineMm) {
  const points = geometry.outlineMm;
  if (points.length < 4 || points.some(p=>p.length!==2 || p.some(n=>!Number.isFinite(n) || n<0 || n>geometry.boardMm)) ||
      points[0][0]!==points.at(-1)[0] || points[0][1]!==points.at(-1)[1]) {
    throw Error('人物轮廓未闭合或超出画幅，请重新生成预览。');
  }
  const coords = points.map(([x,y])=>[offsetX+mm(x),offsetY+mm(y)]);
  outline = eda.pcb_MathPolygon.createPolygon([...coords[0],'L',...coords.slice(1).flat()]);
} else if (!outlines.length) {
  outline = eda.pcb_MathPolygon.createPolygon([0,0,'L',edge,0,edge,edge,0,edge,0,0]);
}
try {
if (outline && !outlines.length) {
  await checkTab();
  const item = await eda.pcb_PrimitivePolyline.create('', L.BOARD_OUTLINE, outline, mm(.1), false);
  outlineId = item?.getState_PrimitiveId();
  if (!outlineId) throw Error('Failed to draw the 100 mm outline');
}
for (const [layer, rects] of Object.entries(geometry.layers)) {
  stats[layer] = {rectangles: rects.length, imagePrimitives: 0};
  for (let start=0; start<rects.length; start+=400) {
    const block = rects.slice(start, start+400);
    const minX = Math.min(...block.map(r=>r[0]));
    const minY = Math.min(...block.map(r=>r[1]));
    const maxX = Math.max(...block.map(r=>r[0]+r[2]));
    const maxY = Math.max(...block.map(r=>r[1]+r[3]));
    const g = mm(geometry.gridMm);
    const paths = block.map(([x,y,w,h]) => {
      const left = (x-minX)*g, right = (x+w-minX)*g;
      const top = (maxY-y)*g, bottom = (maxY-y-h)*g;
      return [left,bottom,'L',right,bottom,right,top,left,top,left,bottom];
    });
    await checkTab();
    const primitive = await eda.pcb_PrimitiveImage.create(
      offsetX+mm(geometry.marginMm)+g*minX, offsetY+edge-mm(geometry.marginMm)-g*minY,
      paths,L[layer],g*(maxX-minX),g*(maxY-minY),0,false,false
    );
    if (!primitive?.getState_PrimitiveId()) throw Error('Image primitive failed on '+layer+' @ '+start);
    created.push(primitive.getState_PrimitiveId());
    stats[layer].imagePrimitives++;
  }
}
await checkTab();
if (outline && originalId) {
  previousOutline = eda.pcb_MathPolygon.createPolygon(outlines[0].getState_Polygon().getSource());
  if (!await eda.pcb_PrimitivePolyline.modify(originalId, {polygon:outline})) throw Error('替换板框失败。');
  await checkTab();
}
if (!await eda.pcb_Document.save()) throw Error('PCB save failed');
} catch (error) {
  if (created.length || outlineId || previousOutline) {
    await checkTab();
    if (previousOutline && !await eda.pcb_PrimitivePolyline.modify(originalId, {polygon:previousOutline})) {
      throw Error('请检查已写入的板框。');
    }
    if (created.length && !await eda.pcb_PrimitiveImage.delete(created)) throw Error('请检查已写入的图元。');
    if (outlineId && !await eda.pcb_PrimitivePolyline.delete([outlineId])) throw Error('请检查已写入的板框。');
  }
  throw error;
}
const persist = await eda.sch_SourceDocument.waitForPersistReady({projectId:identity.uuid});
if (!persist?.ok) throw Error('Persistence barrier did not complete: '+JSON.stringify(persist));
if (existing) return {tab,stats,persist,mask:geometry.mask};
await eda.pcb_Document.zoomToBoardOutline();
const stack = await eda.pcb_Layer.getStackup();
const preview = await eda.dmt_EditorControl.openPcb3DPreview(tab);
if (!preview || !await eda.dmt_EditorControl.waitForDocumentReady(preview)) throw Error('3D view not ready');
await eda.dmt_EditorControl.activateDocument(preview);
return {tab,preview,boardSizeMm:[geometry.boardMm,geometry.boardMm],mask:geometry.mask,
  thicknessMm:stack.totalThickness*.0254,stats,persist};
