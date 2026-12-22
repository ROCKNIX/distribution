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
    const bottom = ["lowerdeck", "cornerstone", "rocknix-bottom-player", "rocknix-bottom-app"];
    const titled = window.resourceClass !== "gamescope" && secondary.test(window.caption);
    const output = (bottom.includes(window.resourceClass) || titled) ?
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

const recent = [];

function forget(window) {
    const index = recent.indexOf(window);
    if (index >= 0) {
        recent.splice(index, 1);
    }
}

workspace.windowActivated.connect(window => {
    if (window) {
        forget(window);
        recent.push(window);
    }
});
workspace.windowRemoved.connect(window => {
    forget(window);
    if (!workspace.activeWindow && recent.length) {
        workspace.activeWindow = recent[recent.length - 1];
    }
});
