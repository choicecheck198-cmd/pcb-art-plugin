const name=settings.name;
const uuid=await eda.dmt_Project.createProject(name,'pcb-art-'+Date.now(),undefined,undefined,'100 x 100 mm artwork / V2 '+settings.mask+' solder-mask card',undefined,EDMT_ProjectFileFormat.EPRJ3);
if(!uuid) throw Error('project creation failed');
if(!await eda.dmt_Project.openProject(uuid)||!await eda.dmt_Project.waitForReady()) throw Error('project open failed');
const boards=await eda.dmt_Board.getAllBoardsInfo();
let pcb=boards.find(b=>b.pcb)?.pcb?.uuid;
if(!pcb){pcb=await eda.dmt_Pcb.createPcb();if(!pcb||!await eda.dmt_Project.waitForReady()) throw Error('PCB creation failed');const info=await eda.dmt_Pcb.getPcbInfo(pcb);if(!info.parentBoardName) {if(!await eda.dmt_Board.createBoard(undefined,pcb)) throw Error('board association failed');}}
const tab=await eda.dmt_EditorControl.openDocument(pcb);
if(!await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('PCB tab not ready');
return {uuid,pcb,tab,project:(await eda.dmt_Project.getCurrentProjectInfo()).friendlyName,workspace:(await eda.dmt_Project.getCurrentProjectInfo()).teamUuid};

