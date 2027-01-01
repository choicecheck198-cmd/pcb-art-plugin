// Run under Windows Script Host's graphical executable.
function quotePath(path) {
    return '"' + path + '"';
}

var args = WScript.Arguments;
var command = quotePath(args.Item(0)) +
    " -NoProfile -NonInteractive -File " + quotePath(args.Item(1)) + " -Worker";
if (args.Length === 3) {
    command += " -EdaCliPath " + quotePath(args.Item(2));
}

WScript.Quit(new ActiveXObject("WScript.Shell").Run(command, 0, true));
