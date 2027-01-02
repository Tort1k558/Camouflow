import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import theme 1.0
import "../components"

Item {
    id: root
    clip: true
    objectName: "browserPage"
    property string tab: "Runtime"
    onTabChanged: settingsScroll.contentY = 0
    // Camoufox comes with uBlock Origin; its name in the list of excluded add-ons is UBO.
    function excludedAddons() { return browserSettingsBridge.excludeAddonsText.split(/[\n,;]+/).map(function(name) { return name.trim() }).filter(function(name) { return name !== "" }) }
    function isAdBlocker(name) { return name.split(".").pop().toUpperCase() === "UBO" }
    readonly property bool isCamoufox: browserSettingsBridge.engine === "camoufox"
    readonly property bool isNative: browserSettingsBridge.engine === "native"
    // A newcomer needs none of the fine settings of Glint; whoever has changed one sees them at once.
    readonly property bool fineChanged: browserSettingsBridge.nativeBinarySource !== "explicit" || browserSettingsBridge.nativeExecutable !== "" || !nativeFields.ownWindow
        || ["", "en-US"].indexOf(browserSettingsBridge.locale) < 0 || ["", "UTC"].indexOf(browserSettingsBridge.timezone) < 0 || browserSettingsBridge.permissionsText !== "" || (isNative && browserSettingsBridge.headlessMode !== "standard")
        || Object.values(browserSettingsBridge.nativeMediaPreferences).some(function(value) { return value !== "" })
    property bool fineOpen: false
    function openChanged() { if (root.isNative && root.fineChanged) root.fineOpen = true }
    // Later: while the engine is being switched, some values are still those of the former one.
    onFineChangedChanged: Qt.callLater(openChanged)
    onIsNativeChanged: Qt.callLater(openChanged)
    Component.onCompleted: Qt.callLater(openChanged)

    function ensureFocusedControlVisible() {
        var window = root.Window.window
        var item = window ? window.activeFocusItem : null
        var ancestor = item
        while (ancestor && ancestor !== content)
            ancestor = ancestor.parent
        if (!item || ancestor !== content)
            return
        var top = item.mapToItem(content, 0, 0).y
        var bottom = top + item.height
        var position = settingsScroll.contentY
        if (top < position + 12)
            position = top - 12
        else if (bottom > position + settingsScroll.height - 12)
            position = bottom - settingsScroll.height + 12
        settingsScroll.contentY = Math.max(0, Math.min(position, Math.max(0, settingsScroll.contentHeight - settingsScroll.height)))
    }

    Connections {
        target: root.Window.window
        function onActiveFocusItemChanged() { root.ensureFocusedControlVisible() }
    }

    FileDialog {
        id: nativeBundleDialog
        title: qsTr("Select a trusted Glint release bundle")
        fileMode: FileDialog.OpenFile
        nameFilters: ["Glint bundles (*.tar.gz)"]
        onAccepted: nativeBundleArchive.text = selectedFile.toString()
    }

    component ToggleRow: Rectangle {
        id: tr
        property string label: qsTr("Toggle")
        property string hint: ""
        property bool checked: false
        signal toggled(bool value)
        width: parent ? parent.width : 300; height: Math.max(52, toggleText.implicitHeight + 16)
        color: "transparent"
        Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 1; color: Theme.borderSubtle }
        Column { id: toggleText; anchors.left: parent.left; anchors.right: sw.left; anchors.rightMargin: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 3
            Text { width: parent.width; wrapMode: Text.WordWrap; text: tr.label; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
            Text { visible: tr.hint !== ""; width: parent.width; wrapMode: Text.WordWrap; text: tr.hint; color: Theme.dim; font.pixelSize: 11 }
        }
        Rectangle { id: sw; width: 40; height: 22; radius: Theme.radiusSm; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; color: tr.checked ? Theme.primary : "transparent"; border.color: tr.activeFocus ? Theme.primaryInk : tr.checked ? Theme.primaryLight : Theme.border; border.width: tr.activeFocus ? 2 : 1
            Rectangle { width: 18; height: 18; radius: 9; y: 2; x: tr.checked ? 20 : 2; color: tr.checked ? Theme.primaryText : Theme.muted; Behavior on x { NumberAnimation { duration: 120 } } }
        }
        activeFocusOnTab: true
        Accessible.role: Accessible.CheckBox
        Accessible.name: label
        Accessible.checked: checked
        Accessible.onToggleAction: tr.toggled(!tr.checked)
        Keys.onSpacePressed: tr.toggled(!tr.checked)
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { tr.forceActiveFocus(); tr.toggled(!tr.checked) } }
    }

    component ModeButton: PrimaryButton {
        id: mb
        property string label: qsTr("Mode")
        property bool active: false
        text: label
        secondary: !active
        height: 36; radius: Theme.radiusSm

    }

    readonly property var sections: root.isNative ? [
        ["Runtime", "Glint configuration", "play", "Independent persistent Chromium profiles"],
        ["Fingerprint", "Glint privacy policy", "globe", "Prepare source-level controls; activation requires verified capabilities"],
        ["Maintenance", "Engine health", "refresh", "Configuration checks and runtime limitations"]
    ].filter(function(section) { return section[0] !== "Fingerprint" || browserSettingsBridge.nativeBinarySource === "managed" }) : [  // only a reviewed release can carry it out
        ["Runtime", "Launch & behavior", "play", "Window mode and humanization"],
        ["Fingerprint", "Fingerprint", "globe", "Screen and browser identity"],
        ["Network", "Network", "network", "Location, proxy and protocols"],
        ["Context", "Browser context", "user", "Navigator, headers and graphics"],
        ["Storage", "Extensions", "plus", "Folders of unpacked extensions and launch options"],
        ["Advanced", "Advanced", "settings", "Raw engine configuration"],
        ["Maintenance", "Engine health", "refresh", "Compatibility and updates"]
    ]
    onSectionsChanged: if (root.tab === "Fingerprint" && !sections.some(function(section) { return section[0] === root.tab })) root.tab = "Runtime"
    readonly property var currentSection: sections.filter(function(section) { return section[0] === root.tab })[0] || sections[0]

    RowLayout {
        id: header
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 28
        spacing: 12
        PageHeader { Layout.fillWidth: true; title: qsTr("Browser engines"); subtitle: qsTr("Defaults for profiles on this computer. Settings of a profile take priority.") }
        PrimaryButton {
            text: qsTr("Reset defaults"); secondary: true
            onClicked: resetDialog.ask(qsTr("Reset browser defaults? Your profiles and session data will not be deleted."), function() { browserSettingsBridge.reset() }, qsTr("Reset defaults"))
        }
        PrimaryButton { text: qsTr("Save changes"); icon: "save"; onClicked: browserSettingsBridge.save() }
    }

    Rectangle {
        id: engineBar
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: header.bottom
        anchors.leftMargin: 28; anchors.rightMargin: 28; anchors.topMargin: 18
        height: 64; radius: Theme.radiusLg; color: Theme.card; border.color: Theme.borderSubtle
        RowLayout {
            anchors.fill: parent; anchors.margins: 12; spacing: 10
            Text { text: qsTr("ENGINE"); color: Theme.dim; font.family: Theme.monoFamily; font.pixelSize: 10; Layout.leftMargin: 6; Layout.rightMargin: 8 }
            ModeButton { label: qsTr("Glint"); active: root.isNative; onClicked: { root.tab = "Runtime"; browserSettingsBridge.setEngine("native") } }
            ModeButton { label: qsTr("Camoufox"); active: root.isCamoufox; onClicked: browserSettingsBridge.setEngine("camoufox") }
            ModeButton { label: "CloakBrowser"; active: !root.isCamoufox && !root.isNative; onClicked: browserSettingsBridge.setEngine("cloakbrowser") }
            Item { Layout.fillWidth: true }
            Text { text: root.isNative ? qsTr("Glint / Chromium ") + (glintBridge.version || glintBridge.availableVersion).split(".")[0] : root.isCamoufox ? qsTr("Firefox / Camoufox") : qsTr("Chromium / CloakBrowser"); color: Theme.muted; font.pixelSize: 12; Layout.rightMargin: 8 }
        }
    }

    Column {
        id: navigation
        anchors.left: parent.left; anchors.top: engineBar.bottom
        anchors.leftMargin: 28; anchors.topMargin: 24
        width: 192; spacing: 6
        Repeater {
            model: root.sections
            delegate: Button {
                id: sectionButton
                required property var modelData
                readonly property bool selected: root.tab === modelData[0]
                width: navigation.width; height: 44
                text: language.shown(modelData[1], language.current)
                onClicked: root.tab = modelData[0]
                background: Rectangle {
                    radius: Theme.radiusSm
                    color: sectionButton.selected ? Theme.selection : sectionButton.hovered ? Theme.subtle : "transparent"
                    border.color: sectionButton.activeFocus ? Theme.primaryInk : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 10
                    LineIcon { name: sectionButton.modelData[2]; size: 17; color: sectionButton.selected ? Theme.primaryInk : Theme.dim; Layout.leftMargin: 10 }
                    Text { text: sectionButton.text; color: sectionButton.selected ? Theme.text : Theme.muted; font.pixelSize: 12; font.weight: sectionButton.selected ? Font.DemiBold : Font.Normal; Layout.fillWidth: true }
                }
            }
        }
    }

    Column {
        id: sectionHeader
        anchors.left: navigation.right; anchors.right: parent.right; anchors.top: engineBar.bottom
        anchors.leftMargin: 28; anchors.rightMargin: 28; anchors.topMargin: 24
        spacing: 6
        Text { text: language.shown(root.currentSection[1], language.current); color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold }
        Text { text: language.shown(root.currentSection[3], language.current); color: Theme.muted; font.pixelSize: 12 }
    }

    Flickable {
        id: settingsScroll
        objectName: "browserSettingsScroll"
        anchors.left: navigation.right; anchors.right: parent.right
        anchors.top: sectionHeader.bottom; anchors.bottom: parent.bottom
        anchors.leftMargin: 28; anchors.rightMargin: 28
        anchors.topMargin: 20; anchors.bottomMargin: 28
        contentWidth: width
        contentHeight: content.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Column {
            id: content
            width: settingsScroll.width - 14
            spacing: 18
            Rectangle {
                objectName: "glintInstallCard"
                visible: root.isNative && root.tab === "Runtime"
                width: parent.width; height: glintCard.implicitHeight + 40
                radius: Theme.radius; color: Theme.card; border.color: Theme.border
                RowLayout {
                    id: glintCard
                    x: 20; y: 20; width: parent.width - 40; spacing: 16
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text { text: glintBridge.installed ? qsTr("Glint ") + glintBridge.version : qsTr("Glint browser"); color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Text {
                            Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                            color: glintBridge.error !== "" ? Theme.danger : Theme.muted
                            text: glintBridge.error !== "" ? language.shown(glintBridge.error, language.current)
                                  : glintBridge.running ? language.shown(glintBridge.stage, language.current) + (glintBridge.stage === "Downloading" ? " " + glintBridge.percent + "%" : "...")
                                  : glintBridge.updateAvailable ? qsTr("A newer build is available (") + glintBridge.downloadSize + qsTr("). Profiles keep their data and what sites know about them.")
                                  : glintBridge.installed ? qsTr("Installed and ready. New Glint profiles use it automatically.")
                                  : glintBridge.available ? qsTr("CamouFlow's own Chromium. Download ") + glintBridge.downloadSize + qsTr(" once and use it for any number of profiles.")
                                  : qsTr("This version of CamouFlow has no Glint package yet. You can point to your own build in the fine settings.")
                        }
                        GlintAnotherWay { Layout.fillWidth: true; visible: glintBridge.unreachable }
                        Rectangle {
                            visible: glintBridge.running
                            Layout.fillWidth: true; Layout.preferredHeight: 6; Layout.topMargin: 4
                            radius: 3; color: Theme.subtle
                            Rectangle { height: parent.height; radius: 3; color: Theme.primaryLight; width: parent.width * (glintBridge.stage === "Downloading" ? glintBridge.percent / 100 : 1) }
                        }
                    }
                    PrimaryButton { objectName: "glintInstall"; visible: !glintBridge.running && glintBridge.available && (!glintBridge.installed || glintBridge.updateAvailable); text: glintBridge.installed ? qsTr("Update") : qsTr("Install"); icon: "save"; onClicked: glintBridge.install() }
                    PrimaryButton { objectName: "glintCancel"; visible: glintBridge.running && glintBridge.canCancel; text: qsTr("Cancel"); secondary: true; onClicked: glintBridge.cancel() }
                }
            }
            RowLayout {
                visible: root.isNative && root.tab === "Runtime"
                width: parent.width; spacing: 16
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13; color: Theme.muted; text: qsTr("Nothing here has to be set up: every profile gets its own computer, and its language and time follow the proxy.") }
                PrimaryButton { objectName: "fineSettings"; secondary: true; text: root.fineOpen ? qsTr("Hide fine settings") : qsTr("Fine settings"); onClicked: root.fineOpen = !root.fineOpen }
            }
            SettingsSection {
                objectName: "nativeConfigurationSection"
                visible: root.isNative && root.tab === "Runtime" && root.fineOpen
                width: parent.width; height: nativeFields.implicitHeight + 100
                title: qsTr("Glint"); subtitle: qsTr("Settings for new Glint profiles. Leave the browser path empty to use the installed Glint."); icon: "play"
                Column {
                    id: nativeFields
                    anchors.fill: parent; spacing: 16
                    // These values mean "automatic": the real window, the language and time zone of the address.
                    readonly property bool ownWindow: browserSettingsBridge.nativeEnvironment === "desktop" && browserSettingsBridge.windowWidth === 1366 && browserSettingsBridge.windowHeight === 768 && browserSettingsBridge.nativeDeviceScaleFactor === 1
                    RowLayout {
                        width: parent.width; spacing: 10
                        ModeButton { Layout.fillWidth: true; label: qsTr("Installed or my own build"); active: browserSettingsBridge.nativeBinarySource === "explicit"; onClicked: browserSettingsBridge.setValue("binary_source", "explicit") }
                        ModeButton { Layout.fillWidth: true; label: qsTr("Managed release"); active: browserSettingsBridge.nativeBinarySource === "managed"; onClicked: browserSettingsBridge.setValue("binary_source", "managed") }
                    }
                    FormField { visible: browserSettingsBridge.nativeBinarySource === "explicit"; width: parent.width; label: qsTr("My own build (optional)"); placeholder: qsTr("Empty = the installed Glint"); text: browserSettingsBridge.nativeExecutable; onEditingFinished: browserSettingsBridge.setValue("executable_path", text) }
                    FormField { visible: browserSettingsBridge.nativeBinarySource === "managed"; width: parent.width; label: qsTr("Native binary store"); placeholder: qsTr("Absolute path to the store with an activated release"); text: browserSettingsBridge.nativeBinaryStore; onEditingFinished: browserSettingsBridge.setValue("binary_store", text) }
                    RowLayout {
                        width: parent.width; spacing: 10
                        ModeButton { Layout.fillWidth: true; label: qsTr("Desktop"); active: browserSettingsBridge.nativeEnvironment === "desktop"; onClicked: browserSettingsBridge.setNativeEnvironment("desktop") }
                        ModeButton { Layout.fillWidth: true; label: qsTr("Mobile Web"); active: browserSettingsBridge.nativeEnvironment === "mobile_web"; onClicked: browserSettingsBridge.setNativeEnvironment("mobile_web") }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Mobile Web changes viewport, DPR and touch, not OS/browser identity. It is not real Android or iOS."); color: Theme.muted; font.pixelSize: 12 }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { Layout.fillWidth: true; label: qsTr("Viewport width"); placeholder: qsTr("Automatic"); text: nativeFields.ownWindow ? "" : String(browserSettingsBridge.windowWidth); onEditingFinished: browserSettingsBridge.setValue("window_width", text.trim() || "1366") }
                        FormField { Layout.fillWidth: true; label: qsTr("Viewport height"); placeholder: qsTr("Automatic"); text: nativeFields.ownWindow ? "" : String(browserSettingsBridge.windowHeight); onEditingFinished: browserSettingsBridge.setValue("window_height", text.trim() || "768") }
                        FormField { Layout.fillWidth: true; label: qsTr("DPR"); placeholder: qsTr("Automatic"); text: nativeFields.ownWindow ? "" : String(browserSettingsBridge.nativeDeviceScaleFactor); onEditingFinished: browserSettingsBridge.setValue("device_scale_factor", text.trim().replace(",", ".") || "1") }
                    }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { Layout.fillWidth: true; label: qsTr("Locale"); placeholder: qsTr("Automatic: by the address"); text: browserSettingsBridge.locale === "en-US" ? "" : browserSettingsBridge.locale; onEditingFinished: browserSettingsBridge.setValue("locale", text.trim().replace("_", "-") || "en-US") }
                        FormField { Layout.fillWidth: true; label: qsTr("Timezone"); placeholder: qsTr("Automatic: by the address"); text: browserSettingsBridge.timezone === "UTC" ? "" : browserSettingsBridge.timezone; onEditingFinished: browserSettingsBridge.setValue("timezone", text.trim() || "UTC") }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Leave these empty unless a site needs something special: then sites see the real window, and the language and time zone of the proxy, as in ordinary Chrome."); color: Theme.muted; font.pixelSize: 12 }
                    ToggleRow { width: parent.width; label: qsTr("Headless"); checked: browserSettingsBridge.headlessMode === "headless"; onToggled: function(value) { browserSettingsBridge.setBool("headless", value) } }
                    MultiField { width: parent.width; label: qsTr("Permissions"); placeholder: qsTr("One supported permission per line"); text: browserSettingsBridge.permissionsText; onEditingFinished: browserSettingsBridge.setValue("permissions", text) }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Persistent storage is always enabled. Canvas text, processor, memory, graphics card and display scale differ between new profiles and never change later. Sound is that of ordinary Chrome. Proxy is assigned to each profile."); color: Theme.muted; font.pixelSize: 12 }
                }
            }
            SettingsSection {
                objectName: "nativeMediaPreferencesSection"
                visible: root.isNative && root.tab === "Runtime" && root.fineOpen
                width: parent.width; height: nativeMediaFields.implicitHeight + 100
                title: qsTr("Page preferences")
                subtitle: qsTr("Per-profile CSS preferences, not OS or hardware emulation")
                Column {
                    id: nativeMediaFields
                    width: parent.width; spacing: 12
                    Repeater {
                        model: browserSettingsBridge.nativeMediaPreferenceOptions
                        delegate: RowLayout {
                            id: mediaPreferenceRow
                            required property var modelData
                            objectName: "nativeMedia-" + modelData.key
                            width: parent.width; spacing: 8
                            Text { text: language.shown(mediaPreferenceRow.modelData.label, language.current); color: Theme.text; font.pixelSize: 12; Layout.fillWidth: true }
                            Repeater {
                                model: mediaPreferenceRow.modelData.choices
                                delegate: ModeButton {
                                    required property var modelData
                                    label: language.shown(modelData.label, language.current)
                                    active: browserSettingsBridge.nativeMediaPreferences[mediaPreferenceRow.modelData.key] === modelData.value
                                    onClicked: browserSettingsBridge.setValue(mediaPreferenceRow.modelData.key, modelData.value)
                                }
                            }
                        }
                    }
                }
            }
            SettingsSection {
                objectName: "nativePrivacySection"
                visible: root.isNative && root.tab === "Fingerprint" && browserSettingsBridge.nativeBinarySource === "managed"  // the ordinary Glint does not carry it out
                width: parent.width; height: nativePrivacyFields.implicitHeight + 100
                title: qsTr("Glint privacy policy"); subtitle: qsTr("Experimental source-level controls; reviewed runtime required."); icon: "globe"
                Column {
                    id: nativePrivacyFields
                    anchors.fill: parent; spacing: 16
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { text: qsTr("Native values"); secondary: true; onClicked: browserSettingsBridge.applyNativePrivacyPreset("native") }
                        PrimaryButton { text: qsTr("Privacy preset"); secondary: true; onClicked: browserSettingsBridge.applyNativePrivacyPreset("privacy") }
                    }
                    Text { objectName: "nativePrivacyStatus"; width: parent.width; wrapMode: Text.WordWrap; text: language.shown(browserSettingsBridge.nativePrivacyStatus, language.current); color: Theme.muted; font.pixelSize: 12 }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { objectName: "nativeCpuLimit"; Layout.fillWidth: true; label: qsTr("CPU ceiling"); placeholder: qsTr("0 = native, 1–64"); text: String(browserSettingsBridge.nativePrivacyPolicy.cpu_limit); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("cpu_limit", text) }
                        FormField { objectName: "nativeMemoryLimit"; Layout.fillWidth: true; label: qsTr("Memory ceiling (GiB)"); placeholder: qsTr("0 = native; 0.25, 0.5, 1, 2, 4, 8, 16"); text: String(browserSettingsBridge.nativePrivacyPolicy.memory_limit); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("memory_limit", text) }
                    }
                    MultiField { objectName: "nativeFontFamilies"; width: parent.width; label: qsTr("Installed font families"); placeholder: qsTr("Empty = native; include Arial; one family per line"); text: browserSettingsBridge.nativePrivacyPolicy.fonts.join("\n"); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("fonts", text) }
                    Text { text: qsTr("Windows text rendering · experimental"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Flow {
                        width: parent.width; spacing: 8
                        Repeater {
                            model: browserSettingsBridge.nativeFontRasterizationOptions
                            delegate: ModeButton {
                                required property var modelData
                                width: 130
                                label: language.shown(modelData.label, language.current)
                                active: browserSettingsBridge.nativePrivacyPolicy.font_rasterization === modelData.value
                                onClicked: browserSettingsBridge.setNativePrivacyValue("font_rasterization", modelData.value)
                            }
                        }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Requires a reviewed managed runtime. Aliased reduces smoothness. ClearType modes may produce identical results."); color: Theme.muted; font.pixelSize: 12 }
                    Text { text: qsTr("Text gamma / contrast · experimental"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    PlainComboBox {
                        objectName: "nativeTextTuning"
                        Accessible.name: qsTr("Windows text gamma and contrast")
                        width: parent.width; height: 40
                        enabled: browserSettingsBridge.nativePrivacyPolicy.font_rasterization === "native"
                        model: browserSettingsBridge.nativeTextTuningOptions; textRole: "label"
                        palette.text: Theme.text
                        currentIndex: {
                            var choices = browserSettingsBridge.nativeTextTuningOptions
                            for (var i = 0; i < choices.length; i++)
                                if (choices[i].value === browserSettingsBridge.nativePrivacyPolicy.text_tuning) return i
                            return -1
                        }
                        onActivated: function(index) { browserSettingsBridge.setNativePrivacyValue("text_tuning", browserSettingsBridge.nativeTextTuningOptions[index].value) }
                        background: Rectangle { radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Requires Native rasterization and a reviewed Windows runtime. Changes native text rendering, not OS/GPU identity. No automatic random assignment."); color: Theme.muted; font.pixelSize: 12 }
                    ToggleRow { width: parent.width; label: qsTr("Restrict non-proxied WebRTC UDP"); hint: qsTr("Routing policy, not a fake IP; some media connections may be unavailable."); checked: browserSettingsBridge.nativePrivacyPolicy.restrict_webrtc; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("restrict_webrtc", value) } }
                    ToggleRow { width: parent.width; label: qsTr("Conceal webdriver exposure"); hint: qsTr("Native getter policy; not general CDP invisibility."); checked: browserSettingsBridge.nativePrivacyPolicy.conceal_automation; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("conceal_automation", value) } }
                    ToggleRow { width: parent.width; label: qsTr("Native headless UA policy"); hint: qsTr("Keep the real version, OS and Client Hints; remove only the headless product prefix."); checked: browserSettingsBridge.nativePrivacyPolicy.native_user_agent; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("native_user_agent", value) } }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Ceilings never invent additional hardware. Select real fonts suitable for your languages. Experimental controls require the reviewed package; unknown or modified runtimes are blocked. Native values keeps the existing runtime usable."); color: Theme.muted; font.pixelSize: 12 }
                }
            }
            SettingsSection {
                width: parent.width; height: diagnosticsFields.implicitHeight + 100
                visible: root.tab === "Maintenance"
                title: qsTr("Engine diagnostics"); subtitle: qsTr("Check the installed engine before updating it."); icon: "refresh"
                Column {
                    id: diagnosticsFields
                    anchors.fill: parent; spacing: 20
                    Rectangle {
                        width: parent.width; height: Math.max(58, statusText.implicitHeight + 28)
                        radius: Theme.radiusSm; color: Theme.subtle
                        Text {
                            id: statusText
                            anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                            anchors.margins: 14
                            text: browserSettingsBridge.compatibilityReport === "Not checked" ? qsTr("Run a compatibility check to verify this engine installation.") : browserSettingsBridge.compatibilityReport
                            textFormat: Text.PlainText
                            color: browserSettingsBridge.compatibilityReport.indexOf("Blocked") >= 0 ? Theme.danger : Theme.muted
                            font.pixelSize: 13; wrapMode: Text.WordWrap
                        }
                    }
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { text: browserSettingsBridge.compatibilityRunning ? qsTr("Checking…") : qsTr("Check compatibility"); icon: "check"; secondary: true; enabled: !browserSettingsBridge.compatibilityRunning; onClicked: browserSettingsBridge.checkCompatibility() }
                        PrimaryButton { visible: !root.isNative; text: qsTr("Check updates"); icon: "refresh"; secondary: true; onClicked: browserSettingsBridge.checkEngineUpdate() }
                        PrimaryButton { visible: !root.isNative; text: qsTr("Update engine"); icon: "save"; enabled: browserSettingsBridge.canUpdateEngine; onClicked: browserSettingsBridge.updateEngine() }
                    }
                }
            }
            SettingsSection {
                objectName: "nativeReleaseSection"
                visible: root.isNative && root.tab === "Maintenance" && browserSettingsBridge.nativeBinarySource === "managed"
                width: parent.width; height: nativeReleaseFields.implicitHeight + 100
                title: qsTr("Local Glint releases"); subtitle: qsTr("Verify before activation; existing versions remain available."); icon: "save"
                Column {
                    id: nativeReleaseFields
                    anchors.fill: parent; spacing: 14
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: qsTr("Select Managed release and its store in Glint configuration first. Obtain the bundle checksum from a trusted publisher; no online catalog is configured."); color: Theme.muted; font.pixelSize: 12 }
                    FormField { id: nativeBundleArchive; objectName: "nativeBundleArchive"; width: parent.width; label: qsTr("Local bundle"); placeholder: qsTr("Absolute path or choose a .tar.gz bundle"); enabled: !browserSettingsBridge.nativeReleaseRunning }
                    PrimaryButton { text: qsTr("Choose bundle"); secondary: true; enabled: !browserSettingsBridge.nativeReleaseRunning; onClicked: nativeBundleDialog.open() }
                    FormField { id: nativeBundleChecksum; objectName: "nativeBundleChecksum"; width: parent.width; label: qsTr("Trusted SHA-256"); placeholder: qsTr("64 lowercase hexadecimal characters"); enabled: !browserSettingsBridge.nativeReleaseRunning }
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { objectName: "nativeInstallRelease"; text: browserSettingsBridge.nativeReleaseRunning ? qsTr("Verifying...") : qsTr("Install and activate"); icon: "save"; enabled: !browserSettingsBridge.nativeReleaseRunning && browserSettingsBridge.nativeBinarySource === "managed" && browserSettingsBridge.nativeBinaryStore !== "" && nativeBundleArchive.text !== "" && nativeBundleChecksum.text !== ""; onClicked: browserSettingsBridge.installNativeRelease(nativeBundleArchive.text, nativeBundleChecksum.text) }
                        PrimaryButton { objectName: "nativeRollbackRelease"; text: qsTr("Rollback"); secondary: true; enabled: !browserSettingsBridge.nativeReleaseRunning && browserSettingsBridge.nativeBinarySource === "managed" && browserSettingsBridge.nativeBinaryStore !== ""; onClicked: browserSettingsBridge.rollbackNativeRelease() }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: language.shown(browserSettingsBridge.nativeReleaseReport, language.current); textFormat: Text.PlainText; color: text.indexOf("Blocked") === 0 ? Theme.danger : Theme.muted; font.pixelSize: 12 }
                }
            }
            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Runtime"
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody1.implicitHeight + 100; title: qsTr("Execution"); subtitle: qsTr("Window and cursor"); icon: "play"; accent: Theme.primary
                    Column { id: sectionBody1; anchors.fill: parent; spacing: 14
                        Text { text: qsTr("Execution mode"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { width: parent.width; spacing: 10
                            readonly property bool offersVirtual: root.isCamoufox && Qt.platform.os === "linux"
                            readonly property real part: offersVirtual ? (width - 20) / 3 : (width - 10) / 2
                            ModeButton { width: parent.part; label: qsTr("Standard"); active: browserSettingsBridge.headlessMode === "standard"; onClicked: browserSettingsBridge.setHeadlessMode("standard") }
                            ModeButton { width: parent.part; label: qsTr("Headless"); active: browserSettingsBridge.headlessMode === "headless"; onClicked: browserSettingsBridge.setHeadlessMode("headless") }
                            ModeButton { width: parent.part; label: qsTr("Virtual"); visible: parent.offersVirtual; active: browserSettingsBridge.headlessMode === "virtual"; onClicked: browserSettingsBridge.setHeadlessMode("virtual") }
                        }
                        ToggleRow { objectName: "adsToggle"; visible: root.isCamoufox; label: qsTr("Block ads (uBlock Origin)"); hint: qsTr("Sites can notice it, and YouTube opens more slowly. Applies when a profile is opened again."); checked: !root.excludedAddons().some(root.isAdBlocker); onToggled: function(value) { var others = root.excludedAddons().filter(function(name) { return !root.isAdBlocker(name) }); browserSettingsBridge.setValue("exclude_addons", (value ? others : others.concat("UBO")).join("\n")) } }
                        ToggleRow { label: qsTr("Human-like cursor"); hint: qsTr("Enable natural mouse movement"); checked: browserSettingsBridge.humanize; onToggled: function(value) { browserSettingsBridge.setHumanizeEnabled(value) } }
                        FormField { visible: root.isCamoufox; width: parent.width; label: qsTr("Cursor duration"); placeholder: qsTr("Auto"); text: browserSettingsBridge.humanizeDuration; onEditingFinished: browserSettingsBridge.setValue("humanize", text) }
                        Text { visible: !root.isCamoufox; text: qsTr("Human preset"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 10) / 2; label: qsTr("Default human"); active: browserSettingsBridge.humanPreset === "default"; onClicked: browserSettingsBridge.setValue("human_preset", "default") }
                            ModeButton { width: (parent.width - 10) / 2; label: qsTr("Careful human"); active: browserSettingsBridge.humanPreset === "careful"; onClicked: browserSettingsBridge.setValue("human_preset", "careful") }
                        }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Mouse speed"); placeholder: qsTr("Auto"); text: browserSettingsBridge.humanMouseSpeed; onEditingFinished: browserSettingsBridge.setValue("human_mouse_speed", text) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Scroll intensity"); placeholder: qsTr("Auto"); text: browserSettingsBridge.humanScrollIntensity; onEditingFinished: browserSettingsBridge.setValue("human_scroll_intensity", parseInt(text || "0")) }
                        }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Typing min ms"); placeholder: qsTr("Auto"); text: browserSettingsBridge.humanTypingDelayMin; onEditingFinished: browserSettingsBridge.setValue("human_typing_delay_min", parseInt(text || "0")) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Typing max ms"); placeholder: qsTr("Auto"); text: browserSettingsBridge.humanTypingDelayMax; onEditingFinished: browserSettingsBridge.setValue("human_typing_delay_max", parseInt(text || "0")) }
                        }
                        ToggleRow { visible: !root.isCamoufox; label: qsTr("Actionability wait"); hint: qsTr("Wait visible/enabled/stable before humanized actions"); checked: browserSettingsBridge.humanActionabilityWait; onToggled: function(value) { browserSettingsBridge.setBool("human_actionability_wait", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody5.implicitHeight + 100; title: root.isCamoufox ? qsTr("Camoufox Storage") : qsTr("Cloak Runtime"); subtitle: root.isCamoufox ? qsTr("Profile persistence") : qsTr("Persistent context / stealth / backend"); icon: "save"; accent: Theme.primary
                    Column { id: sectionBody5; anchors.fill: parent; spacing: 12
                        ToggleRow { label: qsTr("Persistent context"); hint: qsTr("Keep browser session data"); checked: browserSettingsBridge.persistentContext; onToggled: function(value) { browserSettingsBridge.setBool("persistent_context", value) } }
                        ToggleRow { visible: root.isCamoufox; label: qsTr("Enable cache"); hint: qsTr("Camoufox disk/network cache"); checked: browserSettingsBridge.enableCache; onToggled: function(value) { browserSettingsBridge.setBool("enable_cache", value) } }
                        ToggleRow { visible: !root.isCamoufox; label: qsTr("Stealth args"); hint: qsTr("Use cloakbrowser default stealth args"); checked: browserSettingsBridge.stealthArgs; onToggled: function(value) { browserSettingsBridge.setBool("stealth_args", value) } }
                        FormField { visible: !root.isCamoufox; width: parent.width; label: qsTr("Backend"); placeholder: qsTr("Auto"); text: browserSettingsBridge.backend; onEditingFinished: browserSettingsBridge.setValue("backend", text) }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Fingerprint"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody2.implicitHeight + 100; title: qsTr("Operating systems"); subtitle: qsTr("What new profiles claim to run on. Empty = the system of this computer"); icon: "globe"; accent: Theme.success
                    Column { id: sectionBody2; anchors.fill: parent; spacing: 12
                        ToggleRow { label: qsTr("Auto"); hint: qsTr("Use automatic OS selection"); checked: browserSettingsBridge.osAuto; onToggled: function(value) { if (value) browserSettingsBridge.setOsEnabled("auto", true) } }
                        ToggleRow { label: qsTr("Windows"); checked: browserSettingsBridge.osWindows; onToggled: function(value) { browserSettingsBridge.setOsEnabled("windows", value) } }
                        ToggleRow { label: "macOS"; checked: browserSettingsBridge.osMacos; onToggled: function(value) { browserSettingsBridge.setOsEnabled("macos", value) } }
                        ToggleRow { label: qsTr("Linux"); checked: browserSettingsBridge.osLinux; onToggled: function(value) { browserSettingsBridge.setOsEnabled("linux", value) } }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody3.implicitHeight + 100; title: qsTr("Fingerprint"); subtitle: qsTr("What sites learn about the computer"); icon: "globe"; accent: Theme.success
                    Column { id: sectionBody3; anchors.fill: parent; spacing: 14
                        Text { text: qsTr("Platform"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 20) / 3; label: qsTr("Windows"); active: browserSettingsBridge.platform === "windows"; onClicked: browserSettingsBridge.setValue("platform", "windows") }
                            ModeButton { width: (parent.width - 20) / 3; label: "macOS"; active: browserSettingsBridge.platform === "macos"; onClicked: browserSettingsBridge.setValue("platform", "macos") }
                            ModeButton { width: (parent.width - 20) / 3; label: qsTr("Linux"); active: browserSettingsBridge.platform === "linux"; onClicked: browserSettingsBridge.setValue("platform", "linux") }
                        }
                        FormField { width: parent.width; label: qsTr("Fingerprint seed"); placeholder: qsTr("Auto per profile"); text: browserSettingsBridge.fingerprintSeed; onEditingFinished: browserSettingsBridge.setValue("fingerprint_seed", parseInt(text || "0")) }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Platform version"); placeholder: qsTr("Auto"); text: browserSettingsBridge.platformVersion; onEditingFinished: browserSettingsBridge.setValue("platform_version", text) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Brand version"); placeholder: qsTr("Auto"); text: browserSettingsBridge.brandVersion; onEditingFinished: browserSettingsBridge.setValue("brand_version", text) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Brand"); placeholder: qsTr("Auto / Chrome"); text: browserSettingsBridge.brand; onEditingFinished: browserSettingsBridge.setValue("brand", text) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Device memory GB"); placeholder: qsTr("Auto"); text: browserSettingsBridge.deviceMemory; onEditingFinished: browserSettingsBridge.setValue("device_memory", parseInt(text || "0")) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Storage quota MB"); placeholder: qsTr("Auto / 500"); text: browserSettingsBridge.storageQuota; onEditingFinished: browserSettingsBridge.setValue("storage_quota", parseInt(text || "0")) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("WebRTC IP"); placeholder: qsTr("auto / IP"); text: browserSettingsBridge.webrtcIp; onEditingFinished: browserSettingsBridge.setValue("webrtc_ip", text) }
                        }
                        ToggleRow { label: qsTr("Fingerprint noise"); hint: qsTr("Disable only for FPJS troubleshooting"); checked: browserSettingsBridge.fingerprintNoise; onToggled: function(value) { browserSettingsBridge.setBool("fingerprint_noise", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody6.implicitHeight + 100; title: qsTr("Window Size"); subtitle: qsTr("Empty = chosen for each profile"); icon: "dashboard"; accent: Theme.primary
                    Column { id: sectionBody6; anchors.fill: parent; spacing: 16
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Window width"); text: browserSettingsBridge.windowWidth; onEditingFinished: browserSettingsBridge.setValue("window_width", parseInt(text)) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Window height"); text: browserSettingsBridge.windowHeight; onEditingFinished: browserSettingsBridge.setValue("window_height", parseInt(text)) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Screen width"); text: browserSettingsBridge.screenWidth; onEditingFinished: browserSettingsBridge.setValue("screen_width", parseInt(text)) }
                            FormField { width: (parent.width - 16) / 2; label: qsTr("Screen height"); text: browserSettingsBridge.screenHeight; onEditingFinished: browserSettingsBridge.setValue("screen_height", parseInt(text)) }
                        }
                        PrimaryButton { width: 110; text: qsTr("Auto size"); secondary: true; onClicked: { browserSettingsBridge.setValue("window_width", 0); browserSettingsBridge.setValue("window_height", 0); browserSettingsBridge.setValue("screen_width", 0); browserSettingsBridge.setValue("screen_height", 0) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Network"
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody9.implicitHeight + 100; title: qsTr("Locale & Timezone"); subtitle: qsTr("Empty = taken from the country of the proxy"); icon: "globe"; accent: Theme.primary
                    Column { id: sectionBody9; anchors.fill: parent; spacing: 16
                        Row { width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 20) / 3; label: qsTr("Auto"); active: browserSettingsBridge.locale === "" && browserSettingsBridge.timezone === ""; onClicked: { browserSettingsBridge.setValue("locale", ""); browserSettingsBridge.setValue("timezone", "") } }
                            ModeButton { width: (parent.width - 20) / 3; label: "en-US / NY"; active: browserSettingsBridge.locale === "en-US"; onClicked: { browserSettingsBridge.setValue("locale", "en-US"); browserSettingsBridge.setValue("timezone", "America/New_York") } }
                            ModeButton { width: (parent.width - 20) / 3; label: "ru-RU / Moscow"; active: browserSettingsBridge.locale === "ru-RU"; onClicked: { browserSettingsBridge.setValue("locale", "ru-RU"); browserSettingsBridge.setValue("timezone", "Europe/Moscow") } }
                        }
                        FormField { width: parent.width; label: qsTr("Locale override"); placeholder: qsTr("Auto / en-US"); text: browserSettingsBridge.locale; onEditingFinished: browserSettingsBridge.setValue("locale", text) }
                        FormField { width: parent.width; label: qsTr("Timezone override"); placeholder: qsTr("Auto / America/New_York"); text: browserSettingsBridge.timezone; onEditingFinished: browserSettingsBridge.setValue("timezone", text) }
                        ToggleRow { visible: !root.isCamoufox; label: qsTr("GeoIP locale/timezone"); hint: qsTr("Match timezone and locale to proxy IP"); checked: browserSettingsBridge.geoip; onToggled: function(value) { browserSettingsBridge.setBool("geoip", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody10.implicitHeight + 100; title: qsTr("Proxy & Protocol"); subtitle: qsTr("WebRTC, proxy bypass and HTTP/2"); icon: "network"; accent: Theme.success
                    Column { id: sectionBody10; anchors.fill: parent; spacing: 14
                        FormField { visible: !root.isCamoufox; width: parent.width; label: qsTr("WebRTC IP"); placeholder: qsTr("auto / explicit IP / empty"); text: browserSettingsBridge.webrtcIp; onEditingFinished: browserSettingsBridge.setValue("webrtc_ip", text) }
                        FormField { visible: !root.isCamoufox; width: parent.width; label: qsTr("Proxy bypass"); placeholder: qsTr(".google.com,localhost"); text: browserSettingsBridge.proxyBypass; onEditingFinished: browserSettingsBridge.setValue("proxy_bypass", text) }
                        ToggleRow { visible: !root.isCamoufox; label: qsTr("Disable HTTP/2"); hint: qsTr("Only for sites that challenge fresh sessions"); checked: browserSettingsBridge.disableHttp2; onToggled: function(value) { browserSettingsBridge.setBool("disable_http2", value) } }
                        ToggleRow { visible: root.isCamoufox; label: qsTr("Block WebRTC"); checked: browserSettingsBridge.blockWebrtc; onToggled: function(value) { browserSettingsBridge.setBool("block_webrtc", value) } }
                    }
                }
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody11.implicitHeight + 100; title: qsTr("Camoufox Protection"); subtitle: qsTr("Rendering/network restrictions"); icon: "zap"; accent: Theme.warning
                    Column { id: sectionBody11; anchors.fill: parent; spacing: 12
                        ToggleRow { label: qsTr("Block images"); checked: browserSettingsBridge.blockImages; onToggled: function(value) { browserSettingsBridge.setBool("block_images", value) } }
                        ToggleRow { label: qsTr("Disable COOP"); checked: browserSettingsBridge.disableCoop; onToggled: function(value) { browserSettingsBridge.setBool("disable_coop", value) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Context"
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: 350; title: root.isCamoufox ? qsTr("Camoufox Navigator") : qsTr("CloakBrowser Navigator"); subtitle: root.isCamoufox ? qsTr("navigator_overrides + Accept-Language") : qsTr("Chromium context options"); icon: "user"; accent: Theme.primary
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        RowLayout { Layout.fillWidth: true; spacing: 12
                            FormField { Layout.fillWidth: true; Layout.preferredHeight: 62; label: qsTr("User Agent"); placeholder: qsTr("Auto"); text: browserSettingsBridge.userAgent; onEditingFinished: browserSettingsBridge.setValue("user_agent", text) }
                            PrimaryButton { text: qsTr("Auto UA"); secondary: true; Layout.preferredWidth: 110; Layout.alignment: Qt.AlignBottom; onClicked: browserSettingsBridge.setValue("user_agent", "") }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ToggleRow { Layout.fillWidth: true; label: qsTr("Ignore HTTPS"); checked: browserSettingsBridge.ignoreHttpsErrors; onToggled: function(value) { browserSettingsBridge.setBool("ignore_https_errors", value) } }
                            ToggleRow { Layout.fillWidth: true; label: "JavaScript"; checked: browserSettingsBridge.javaScriptEnabled; onToggled: function(value) { browserSettingsBridge.setBool("java_script_enabled", value) } }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ToggleRow { Layout.fillWidth: true; label: qsTr("Bypass CSP"); checked: browserSettingsBridge.bypassCsp; onToggled: function(value) { browserSettingsBridge.setBool("bypass_csp", value) } }
                            ToggleRow { Layout.fillWidth: true; label: qsTr("Downloads"); checked: browserSettingsBridge.acceptDownloads; onToggled: function(value) { browserSettingsBridge.setBool("accept_downloads", value) } }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 16
                            FormField { Layout.fillWidth: true; Layout.preferredHeight: 62; label: qsTr("CPU cores"); text: browserSettingsBridge.cpuCores; onEditingFinished: browserSettingsBridge.setValue("hardware_concurrency", parseInt(text)) }
                            PrimaryButton { text: qsTr("Auto CPU"); secondary: true; Layout.preferredWidth: 110; Layout.alignment: Qt.AlignBottom; onClicked: browserSettingsBridge.setValue("hardware_concurrency", 0) }
                        }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: 500; title: qsTr("Headers & Permissions"); subtitle: qsTr("Sent with every request and granted to every site"); icon: "check"; accent: Theme.warning
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; fieldHeight: 190; label: qsTr("Extra HTTP headers JSON"); placeholder: "{\n  \"DNT\": \"1\"\n}"; text: browserSettingsBridge.extraHttpHeadersText; onEditingFinished: browserSettingsBridge.setValue("extra_http_headers", text) }
                        MultiField { width: parent.width; fieldHeight: 160; label: qsTr("Permissions"); placeholder: "geolocation\nnotifications\ncamera\nmicrophone"; text: browserSettingsBridge.permissionsText; onEditingFinished: browserSettingsBridge.setValue("permissions", text) }
                        FormField { Layout.fillWidth: true; label: qsTr("Storage state path"); placeholder: "state.json"; text: browserSettingsBridge.storageStatePath; onEditingFinished: browserSettingsBridge.setValue("storage_state_path", text) }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: root.isCamoufox ? 350 : 500; title: root.isCamoufox ? qsTr("Camoufox WebGL") : qsTr("CloakBrowser GPU"); subtitle: root.isCamoufox ? qsTr("Validated webgl_config pair") : qsTr("Fingerprint GPU launch args"); icon: "settings"; accent: Theme.success
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        FormField { Layout.fillWidth: true; label: qsTr("WebGL / GPU vendor"); placeholder: qsTr("Auto"); text: browserSettingsBridge.webglVendor; onEditingFinished: browserSettingsBridge.setValue("webgl_vendor", text) }
                        FormField { Layout.fillWidth: true; label: qsTr("WebGL / GPU renderer"); placeholder: qsTr("Auto"); text: browserSettingsBridge.webglRenderer; onEditingFinished: browserSettingsBridge.setValue("webgl_renderer", text) }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ModeButton { Layout.fillWidth: true; label: qsTr("Auto GPU"); active: browserSettingsBridge.webglVendor === "" && browserSettingsBridge.webglRenderer === ""; onClicked: { browserSettingsBridge.setValue("webgl_vendor", ""); browserSettingsBridge.setValue("webgl_renderer", "") } }
                            ModeButton { visible: !root.isCamoufox; Layout.fillWidth: true; label: qsTr("NVIDIA"); active: browserSettingsBridge.webglVendor.indexOf("NVIDIA") >= 0; onClicked: { browserSettingsBridge.setValue("webgl_vendor", "NVIDIA Corporation"); browserSettingsBridge.setValue("webgl_renderer", "NVIDIA GeForce RTX") } }
                            ModeButton { visible: !root.isCamoufox; Layout.fillWidth: true; label: qsTr("Intel"); active: browserSettingsBridge.webglVendor.indexOf("Intel") >= 0; onClicked: { browserSettingsBridge.setValue("webgl_vendor", "Intel Inc."); browserSettingsBridge.setValue("webgl_renderer", "Intel Iris OpenGL Engine") } }
                        }
                        RowLayout { visible: !root.isCamoufox; Layout.fillWidth: true; spacing: 10
                            ModeButton { Layout.fillWidth: true; label: qsTr("Auto"); active: browserSettingsBridge.colorScheme === ""; onClicked: browserSettingsBridge.setValue("color_scheme", "") }
                            ModeButton { Layout.fillWidth: true; label: qsTr("Light"); active: browserSettingsBridge.colorScheme === "light"; onClicked: browserSettingsBridge.setValue("color_scheme", "light") }
                            ModeButton { Layout.fillWidth: true; label: qsTr("Dark"); active: browserSettingsBridge.colorScheme === "dark"; onClicked: browserSettingsBridge.setValue("color_scheme", "dark") }
                        }
                        ToggleRow { visible: root.isCamoufox; width: parent.width; label: qsTr("Block WebGL"); checked: browserSettingsBridge.blockWebgl; onToggled: function(value) { browserSettingsBridge.setBool("block_webgl", value) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Storage"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody12.implicitHeight + 100; title: qsTr("Fonts and add-on folders"); subtitle: qsTr("To add from a store, use the Extensions page"); icon: "plus"; accent: Theme.primary
                    Column { id: sectionBody12; anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; label: qsTr("Fonts"); placeholder: qsTr("One font per line"); text: browserSettingsBridge.fontsText; onEditingFinished: browserSettingsBridge.setValue("fonts", text) }
                        MultiField { width: parent.width; label: qsTr("Addons"); placeholder: qsTr("Path or addon id per line"); text: browserSettingsBridge.addonsText; onEditingFinished: browserSettingsBridge.setValue("addons", text) }
                        MultiField { width: parent.width; label: qsTr("Exclude addons"); placeholder: qsTr("Addon ids to exclude"); text: browserSettingsBridge.excludeAddonsText; onEditingFinished: browserSettingsBridge.setValue("exclude_addons", text) }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody13.implicitHeight + 100; title: qsTr("Extension folders and launch options"); subtitle: qsTr("To add from a store, use the Extensions page"); icon: "settings"; accent: Theme.success
                    Column { id: sectionBody13; anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; label: qsTr("Extension paths"); placeholder: qsTr("One extension path per line"); text: browserSettingsBridge.extensionPathsText; onEditingFinished: browserSettingsBridge.setValue("extension_paths", text) }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Advanced"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody14.implicitHeight + 100; title: qsTr("Navigator Overrides"); subtitle: qsTr("Raw Camoufox navigator_overrides JSON"); icon: "user"; accent: Theme.primary
                    Column { id: sectionBody14; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 250; label: qsTr("navigator_overrides JSON"); placeholder: "{\n  \"platform\": \"Win32\",\n  \"languages\": [\"en-US\", \"en\"]\n}"; text: browserSettingsBridge.navigatorOverridesText; onEditingFinished: browserSettingsBridge.setValue("navigator_overrides", text) }
                    }
                }
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody15.implicitHeight + 100; title: qsTr("Window Overrides"); subtitle: qsTr("Raw Camoufox window_overrides JSON"); icon: "dashboard"; accent: Theme.success
                    Column { id: sectionBody15; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 250; label: qsTr("window_overrides JSON"); placeholder: "{\n  \"screen\": {\"availWidth\": 1920}\n}"; text: browserSettingsBridge.windowOverridesText; onEditingFinished: browserSettingsBridge.setValue("window_overrides", text) }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody16.implicitHeight + 100; title: qsTr("Raw Launch Arguments"); subtitle: qsTr("One Chromium/Cloak flag per line"); icon: "settings"; accent: Theme.primary
                    Column { id: sectionBody16; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 310; label: qsTr("Launch arguments"); placeholder: "--fingerprint-noise=false\n--disable-http2"; text: browserSettingsBridge.launchArgsText; onEditingFinished: browserSettingsBridge.setValue("launch_args", text) }
                    }
                }
            }
        }
    }

    ConfirmDialog { id: resetDialog }
}
