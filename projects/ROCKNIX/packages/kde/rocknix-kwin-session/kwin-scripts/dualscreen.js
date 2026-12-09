const mainName = "@MAIN@";
const secondName = "@SECOND@";
const secondary = /Secondary|\[w2\]|Sub|Bottom|Screen 2|GamePad/;

function screenByName(name) {
    return workspace.screens.find(screen => screen.name === name);
}

// output_monitor disables the main screen while an external display is
// connected; the external display then takes its place.
function mainScreen() {
    return screenByName(mainName) || workspace.screens.find(screen => screen.name !== secondName);
}

function place(window) {
    if (!window.normalWindow || !window.fullScreen) {
        return;
    }
    const output = (window.resourceClass === "lowerdeck" || secondary.test(window.caption)) ?
        screenByName(secondName) : mainScreen();
    if (output && window.output !== output) {
        workspace.sendClientToScreen(window, output);
    }
}

function placeAll() {
    workspace.windowList().forEach(place);
}

placeAll();
workspace.windowAdded.connect(window => {
    place(window);
    window.captionChanged.connect(() => place(window));
    window.fullScreenChanged.connect(() => place(window));
});
workspace.screensChanged.connect(placeAll);
