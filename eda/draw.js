const project = await eda.dmt_Project.getCurrentProjectInfo();
if (project?.uuid !== identity.uuid) throw Error('Unexpected target project');
const tab = await eda.dmt_EditorControl.openDocument(identity.pcb);
await eda.dmt_EditorControl.activateDocument(tab);
if (!await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('PCB tab not ready');
const L = EPCB_LayerId;
const mm = n => n / .0254;
const edge = mm(geometry.boardMm);
const outline = eda.pcb_MathPolygon.createPolygon(
  [0,0,'L',edge,0,edge,edge,0,edge,0,0]
);
if (!await eda.pcb_PrimitivePolyline.create('', L.BOARD_OUTLINE, outline, mm(.1), false)) {
  throw Error('Failed to draw the 100 mm outline');
}
const stats = {};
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
    const primitive = await eda.pcb_PrimitiveImage.create(
      mm(geometry.marginMm)+g*minX, edge-mm(geometry.marginMm)-g*minY,
      paths,L[layer],g*(maxX-minX),g*(maxY-minY),0,false,false
    );
    if (!primitive?.getState_PrimitiveId()) throw Error('Image primitive failed on '+layer+' @ '+start);
    stats[layer].imagePrimitives++;
  }
}
if (!await eda.pcb_Document.save()) throw Error('PCB save failed');
const persist = await eda.sch_SourceDocument.waitForPersistReady({projectId:identity.uuid});
if (!persist?.ok) throw Error('Persistence barrier did not complete: '+JSON.stringify(persist));
await eda.pcb_Document.zoomToBoardOutline();
const stack = await eda.pcb_Layer.getStackup();
const preview = await eda.dmt_EditorControl.openPcb3DPreview(tab);
if (!preview || !await eda.dmt_EditorControl.waitForDocumentReady(preview)) throw Error('3D view not ready');
await eda.dmt_EditorControl.activateDocument(preview);
return {tab,preview,boardSizeMm:[geometry.boardMm,geometry.boardMm],mask:geometry.mask,
  thicknessMm:stack.totalThickness*.0254,stats,persist};
