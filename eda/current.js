async function currentPCB() {
  const project = await eda.dmt_Project.getCurrentProjectInfo();
  const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  if (!project || doc?.documentType !== EDMT_EditorDocumentType.PCB ||
      doc.parentProjectUuid !== project.uuid) return null;
  const boards = await eda.dmt_Board.getAllBoardsInfo();
  const pcb = boards.find(board => board.pcb?.uuid === doc.uuid)?.pcb;
  if (!pcb) return null;
  const outlines = await eda.pcb_PrimitivePolyline.getAll(undefined, EPCB_LayerId.BOARD_OUTLINE);
  return {uuid:project.uuid, project:project.friendlyName, pcb:pcb.uuid, name:pcb.name, tab:doc.tabId,
    outlineId:outlines[0]?.getState_PrimitiveId() || null};
}

return await currentPCB();
