const p = await eda.dmt_Project.getCurrentProjectInfo();
if (p?.uuid !== identity.uuid) throw Error('Unexpected preview project');
const preview = '2d-' + identity.tab;
await eda.dmt_EditorControl.activateDocument(preview);
if (!await eda.dmt_EditorControl.waitForDocumentReady(preview)) throw Error('3D tab not ready');
const target = {x:1968.50390625,y:1968.50390625,z:31.4921171875};
const poses = [
  {name:'EDA-3D-oblique.png',position:{x:target.x+1550,y:target.y-7500,z:13600}},
  {name:'EDA-3D-top.png',position:{x:target.x,y:target.y,z:15172.949271878033}}
];
const captured = [];
for (const {name,position} of poses) {
  await eda.pcb_3DPreview.setCamera({
    position,target,up:{x:0,y:1,z:0},scale:.1760052447804428,isOrth:false
  });
  await new Promise(resolve=>eda.sys_Timer.setTimeoutTimer('pcb-art-'+name, 1400, resolve));
  const image = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(preview);
  if (!image?.size) throw Error('Blank '+name);
  if (!await eda.sys_FileSystem.saveFileToFileSystem(outputPath+'/'+name,image)) throw Error('Cannot save '+name);
  captured.push({name,bytes:image.size});
}
return {project:p.friendlyName,preview,captured,engine:await eda.pcb_3DPreview.getEngineInfo()};
