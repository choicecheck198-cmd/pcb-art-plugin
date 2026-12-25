// Keep the CLI code file small even for dense artwork. The data stays on disk.
const file = await eda.sys_FileSystem.readFileFromFileSystem(geometryPath);
if (!file) throw Error('无法读取图层文件，请检查本机文件访问权限。');
const geometry = JSON.parse(await file.text());
for (const [layer, rectangles] of Object.entries(geometry.layers)) {
  if (rectangles.length !== geometry.summary.rectangles[layer]) {
    throw Error('图层数据不完整，请重新生成预览。');
  }
}
