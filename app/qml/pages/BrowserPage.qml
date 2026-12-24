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
    readonly property bool isCamoufox: browserSettingsBridge.engine === "camoufox"
    readonly property bool isNative: browserSettingsBridge.engine === "native"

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
        title: "Select a trusted Glint release bundle"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Glint bundles (*.tar.gz)"]
        onAccepted: nativeBundleArchive.text = selectedFile.toString()
    }

    component ToggleRow: Rectangle {
        id: tr
        property string label: "Toggle"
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
        property string label: "Mode"
        property bool active: false
        text: label
        secondary: !active
        height: 36; radius: Theme.radiusSm

    }

    readonly property var sections: root.isNative ? [
        ["Runtime", "Glint configuration", "play", "Independent persistent Chromium profiles"],
        ["Fingerprint", "Glint privacy policy", "globe", "Prepare source-level controls; activation requires verified capabilities"],
        ["Maintenance", "Engine health", "refresh", "Configuration checks and runtime limitations"]
    ] : [
        ["Runtime", "Launch & behavior", "play", "Window mode and humanization"],
        ["Fingerprint", "Fingerprint", "globe", "Screen and browser identity"],
        ["Network", "Network", "network", "Location, proxy and protocols"],
        ["Context", "Browser context", "user", "Navigator, headers and graphics"],
        ["Storage", "Extensions", "plus", "Folders of unpacked extensions and launch options"],
        ["Advanced", "Advanced", "settings", "Raw engine configuration"],
        ["Maintenance", "Engine health", "refresh", "Compatibility and updates"]
    ]
    readonly property var currentSection: sections.filter(function(section) { return section[0] === root.tab })[0] || sections[0]

    RowLayout {
        id: header
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 28
        spacing: 12
        PageHeader { Layout.fillWidth: true; title: "Browser engines"; subtitle: "Defaults for profiles on this computer. Settings of a profile take priority." }
        PrimaryButton {
            text: "Reset defaults"; secondary: true
            onClicked: resetDialog.ask("Reset browser defaults? Your profiles and session data will not be deleted.", function() { browserSettingsBridge.reset() }, "Reset defaults")
        }
        PrimaryButton { text: "Save changes"; icon: "save"; onClicked: browserSettingsBridge.save() }
    }

    Rectangle {
        id: engineBar
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: header.bottom
        anchors.leftMargin: 28; anchors.rightMargin: 28; anchors.topMargin: 18
        height: 64; radius: Theme.radiusLg; color: Theme.card; border.color: Theme.borderSubtle
        RowLayout {
            anchors.fill: parent; anchors.margins: 12; spacing: 10
            Text { text: "ENGINE"; color: Theme.dim; font.family: Theme.monoFamily; font.pixelSize: 10; Layout.leftMargin: 6; Layout.rightMargin: 8 }
            ModeButton { label: "Camoufox"; active: root.isCamoufox; onClicked: browserSettingsBridge.setEngine("camoufox") }
            ModeButton { label: "CloakBrowser"; active: !root.isCamoufox && !root.isNative; onClicked: browserSettingsBridge.setEngine("cloakbrowser") }
            ModeButton { label: "Glint"; active: root.isNative; onClicked: { root.tab = "Runtime"; browserSettingsBridge.setEngine("native") } }
            Item { Layout.fillWidth: true }
            Text { text: root.isNative ? "Glint / preview" : root.isCamoufox ? "Firefox / Camoufox" : "Chromium / CloakBrowser"; color: Theme.muted; font.pixelSize: 12; Layout.rightMargin: 8 }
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
                text: modelData[1]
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
        Text { text: root.currentSection[1]; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold }
        Text { text: root.currentSection[3]; color: Theme.muted; font.pixelSize: 12 }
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
                        Text { text: glintBridge.installed ? "Glint " + glintBridge.version : "Glint browser"; color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                        Text {
                            Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                            color: glintBridge.error !== "" ? Theme.danger : Theme.muted
                            text: glintBridge.error !== "" ? glintBridge.error
                                  : glintBridge.running ? glintBridge.stage + (glintBridge.stage === "Downloading" ? " " + glintBridge.percent + "%" : "...")
                                  : glintBridge.updateAvailable ? "A newer build is available (" + glintBridge.downloadSize + "). Profiles keep their data and what sites know about them."
                                  : glintBridge.installed ? "Installed and ready. New Glint profiles use it automatically."
                                  : glintBridge.available ? "CamouFlow's own Chromium. Download " + glintBridge.downloadSize + " once and use it for any number of profiles."
                                  : "This version of CamouFlow has no Glint package yet. You can point to your own build below."
                        }
                        Rectangle {
                            visible: glintBridge.running
                            Layout.fillWidth: true; Layout.preferredHeight: 6; Layout.topMargin: 4
                            radius: 3; color: Theme.subtle
                            Rectangle { height: parent.height; radius: 3; color: Theme.primaryLight; width: parent.width * (glintBridge.stage === "Downloading" ? glintBridge.percent / 100 : 1) }
                        }
                    }
                    PrimaryButton { objectName: "glintInstall"; visible: !glintBridge.running && glintBridge.available && (!glintBridge.installed || glintBridge.updateAvailable); text: glintBridge.installed ? "Update" : "Install"; icon: "save"; onClicked: glintBridge.install() }
                    PrimaryButton { objectName: "glintCancel"; visible: glintBridge.running; text: "Cancel"; secondary: true; onClicked: glintBridge.cancel() }
                }
            }
            SettingsSection {
                objectName: "nativeConfigurationSection"
                visible: root.isNative && root.tab === "Runtime"
                width: parent.width; height: nativeFields.implicitHeight + 100
                title: "Glint"; subtitle: "Settings for new Glint profiles. Leave the browser path empty to use the installed Glint."; icon: "play"
                Column {
                    id: nativeFields
                    anchors.fill: parent; spacing: 16
                    RowLayout {
                        width: parent.width; spacing: 10
                        ModeButton { Layout.fillWidth: true; label: "Installed or my own build"; active: browserSettingsBridge.nativeBinarySource === "explicit"; onClicked: browserSettingsBridge.setValue("binary_source", "explicit") }
                        ModeButton { Layout.fillWidth: true; label: "Managed release"; active: browserSettingsBridge.nativeBinarySource === "managed"; onClicked: browserSettingsBridge.setValue("binary_source", "managed") }
                    }
                    FormField { visible: browserSettingsBridge.nativeBinarySource === "explicit"; width: parent.width; label: "My own build (optional)"; placeholder: "Empty = the installed Glint"; text: browserSettingsBridge.nativeExecutable; onEditingFinished: browserSettingsBridge.setValue("executable_path", text) }
                    FormField { visible: browserSettingsBridge.nativeBinarySource === "managed"; width: parent.width; label: "Native binary store"; placeholder: "Absolute path to the store with an activated release"; text: browserSettingsBridge.nativeBinaryStore; onEditingFinished: browserSettingsBridge.setValue("binary_store", text) }
                    RowLayout {
                        width: parent.width; spacing: 10
                        ModeButton { Layout.fillWidth: true; label: "Desktop"; active: browserSettingsBridge.nativeEnvironment === "desktop"; onClicked: browserSettingsBridge.setNativeEnvironment("desktop") }
                        ModeButton { Layout.fillWidth: true; label: "Mobile Web"; active: browserSettingsBridge.nativeEnvironment === "mobile_web"; onClicked: browserSettingsBridge.setNativeEnvironment("mobile_web") }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Mobile Web changes viewport, DPR and touch, not OS/browser identity. It is not real Android or iOS."; color: Theme.muted; font.pixelSize: 12 }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { Layout.fillWidth: true; label: "Viewport width"; text: String(browserSettingsBridge.windowWidth); onEditingFinished: browserSettingsBridge.setValue("window_width", text) }
                        FormField { Layout.fillWidth: true; label: "Viewport height"; text: String(browserSettingsBridge.windowHeight); onEditingFinished: browserSettingsBridge.setValue("window_height", text) }
                        FormField { Layout.fillWidth: true; label: "DPR"; text: String(browserSettingsBridge.nativeDeviceScaleFactor); onEditingFinished: browserSettingsBridge.setValue("device_scale_factor", text) }
                    }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { Layout.fillWidth: true; label: "Locale"; text: browserSettingsBridge.locale; onEditingFinished: browserSettingsBridge.setValue("locale", text) }
                        FormField { Layout.fillWidth: true; label: "Timezone"; text: browserSettingsBridge.timezone; onEditingFinished: browserSettingsBridge.setValue("timezone", text) }
                    }
                    ToggleRow { width: parent.width; label: "Headless"; checked: browserSettingsBridge.headlessMode === "headless"; onToggled: function(value) { browserSettingsBridge.setBool("headless", value) } }
                    MultiField { width: parent.width; label: "Permissions"; placeholder: "One supported permission per line"; text: browserSettingsBridge.permissionsText; onEditingFinished: browserSettingsBridge.setValue("permissions", text) }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Persistent storage is always enabled. Canvas text, processor, memory, graphics card and display scale differ between new profiles and never change later. Sound is that of ordinary Chrome. Proxy is assigned to each profile."; color: Theme.muted; font.pixelSize: 12 }
                }
            }
            SettingsSection {
                objectName: "nativeMediaPreferencesSection"
                visible: root.isNative && root.tab === "Runtime"
                width: parent.width; height: nativeMediaFields.implicitHeight + 100
                title: "Page preferences"
                subtitle: "Per-profile CSS preferences, not OS or hardware emulation"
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
                            Text { text: mediaPreferenceRow.modelData.label; color: Theme.text; font.pixelSize: 12; Layout.fillWidth: true }
                            Repeater {
                                model: mediaPreferenceRow.modelData.choices
                                delegate: ModeButton {
                                    required property var modelData
                                    label: modelData.label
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
                visible: root.isNative && root.tab === "Fingerprint"
                width: parent.width; height: nativePrivacyFields.implicitHeight + 100
                title: "Glint privacy policy"; subtitle: "Experimental source-level controls; reviewed runtime required."; icon: "globe"
                Column {
                    id: nativePrivacyFields
                    anchors.fill: parent; spacing: 16
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { text: "Native values"; secondary: true; onClicked: browserSettingsBridge.applyNativePrivacyPreset("native") }
                        PrimaryButton { text: "Privacy preset"; secondary: true; onClicked: browserSettingsBridge.applyNativePrivacyPreset("privacy") }
                    }
                    Text { objectName: "nativePrivacyStatus"; width: parent.width; wrapMode: Text.WordWrap; text: browserSettingsBridge.nativePrivacyStatus; color: Theme.muted; font.pixelSize: 12 }
                    RowLayout {
                        width: parent.width; spacing: 12
                        FormField { objectName: "nativeCpuLimit"; Layout.fillWidth: true; label: "CPU ceiling"; placeholder: "0 = native, 1–64"; text: String(browserSettingsBridge.nativePrivacyPolicy.cpu_limit); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("cpu_limit", text) }
                        FormField { objectName: "nativeMemoryLimit"; Layout.fillWidth: true; label: "Memory ceiling (GiB)"; placeholder: "0 = native; 0.25, 0.5, 1, 2, 4, 8, 16"; text: String(browserSettingsBridge.nativePrivacyPolicy.memory_limit); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("memory_limit", text) }
                    }
                    MultiField { objectName: "nativeFontFamilies"; width: parent.width; label: "Installed font families"; placeholder: "Empty = native; include Arial; one family per line"; text: browserSettingsBridge.nativePrivacyPolicy.fonts.join("\n"); onEditingFinished: browserSettingsBridge.setNativePrivacyValue("fonts", text) }
                    Text { text: "Windows text rendering · experimental"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Flow {
                        width: parent.width; spacing: 8
                        Repeater {
                            model: browserSettingsBridge.nativeFontRasterizationOptions
                            delegate: ModeButton {
                                required property var modelData
                                width: 130
                                label: modelData.label
                                active: browserSettingsBridge.nativePrivacyPolicy.font_rasterization === modelData.value
                                onClicked: browserSettingsBridge.setNativePrivacyValue("font_rasterization", modelData.value)
                            }
                        }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Requires a reviewed managed runtime. Aliased reduces smoothness. ClearType modes may produce identical results."; color: Theme.muted; font.pixelSize: 12 }
                    Text { text: "Text gamma / contrast · experimental"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    PlainComboBox {
                        objectName: "nativeTextTuning"
                        Accessible.name: "Windows text gamma and contrast"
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
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Requires Native rasterization and a reviewed Windows runtime. Changes native text rendering, not OS/GPU identity. No automatic random assignment."; color: Theme.muted; font.pixelSize: 12 }
                    ToggleRow { width: parent.width; label: "Restrict non-proxied WebRTC UDP"; hint: "Routing policy, not a fake IP; some media connections may be unavailable."; checked: browserSettingsBridge.nativePrivacyPolicy.restrict_webrtc; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("restrict_webrtc", value) } }
                    ToggleRow { width: parent.width; label: "Conceal webdriver exposure"; hint: "Native getter policy; not general CDP invisibility."; checked: browserSettingsBridge.nativePrivacyPolicy.conceal_automation; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("conceal_automation", value) } }
                    ToggleRow { width: parent.width; label: "Native headless UA policy"; hint: "Keep the real version, OS and Client Hints; remove only the headless product prefix."; checked: browserSettingsBridge.nativePrivacyPolicy.native_user_agent; onToggled: function(value) { browserSettingsBridge.setNativePrivacyValue("native_user_agent", value) } }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Ceilings never invent additional hardware. Select real fonts suitable for your languages. Experimental controls require the reviewed package; unknown or modified runtimes are blocked. Native values keeps the existing runtime usable."; color: Theme.muted; font.pixelSize: 12 }
                }
            }
            SettingsSection {
                width: parent.width; height: diagnosticsFields.implicitHeight + 100
                visible: root.tab === "Maintenance"
                title: "Engine diagnostics"; subtitle: "Check the installed engine before updating it."; icon: "refresh"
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
                            text: browserSettingsBridge.compatibilityReport === "Not checked" ? "Run a compatibility check to verify this engine installation." : browserSettingsBridge.compatibilityReport
                            textFormat: Text.PlainText
                            color: browserSettingsBridge.compatibilityReport.indexOf("Blocked") >= 0 ? Theme.danger : Theme.muted
                            font.pixelSize: 13; wrapMode: Text.WordWrap
                        }
                    }
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { text: browserSettingsBridge.compatibilityRunning ? "Checking…" : "Check compatibility"; icon: "check"; secondary: true; enabled: !browserSettingsBridge.compatibilityRunning; onClicked: browserSettingsBridge.checkCompatibility() }
                        PrimaryButton { visible: !root.isNative; text: "Check updates"; icon: "refresh"; secondary: true; onClicked: browserSettingsBridge.checkEngineUpdate() }
                        PrimaryButton { visible: !root.isNative; text: "Update engine"; icon: "save"; enabled: browserSettingsBridge.canUpdateEngine; onClicked: browserSettingsBridge.updateEngine() }
                    }
                }
            }
            SettingsSection {
                objectName: "nativeReleaseSection"
                visible: root.isNative && root.tab === "Maintenance"
                width: parent.width; height: nativeReleaseFields.implicitHeight + 100
                title: "Local Glint releases"; subtitle: "Verify before activation; existing versions remain available."; icon: "save"
                Column {
                    id: nativeReleaseFields
                    anchors.fill: parent; spacing: 14
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: "Select Managed release and its store in Glint configuration first. Obtain the bundle checksum from a trusted publisher; no online catalog is configured."; color: Theme.muted; font.pixelSize: 12 }
                    FormField { id: nativeBundleArchive; objectName: "nativeBundleArchive"; width: parent.width; label: "Local bundle"; placeholder: "Absolute path or choose a .tar.gz bundle"; enabled: !browserSettingsBridge.nativeReleaseRunning }
                    PrimaryButton { text: "Choose bundle"; secondary: true; enabled: !browserSettingsBridge.nativeReleaseRunning; onClicked: nativeBundleDialog.open() }
                    FormField { id: nativeBundleChecksum; objectName: "nativeBundleChecksum"; width: parent.width; label: "Trusted SHA-256"; placeholder: "64 lowercase hexadecimal characters"; enabled: !browserSettingsBridge.nativeReleaseRunning }
                    Flow {
                        width: parent.width; spacing: 10
                        PrimaryButton { objectName: "nativeInstallRelease"; text: browserSettingsBridge.nativeReleaseRunning ? "Verifying..." : "Install and activate"; icon: "save"; enabled: !browserSettingsBridge.nativeReleaseRunning && browserSettingsBridge.nativeBinarySource === "managed" && browserSettingsBridge.nativeBinaryStore !== "" && nativeBundleArchive.text !== "" && nativeBundleChecksum.text !== ""; onClicked: browserSettingsBridge.installNativeRelease(nativeBundleArchive.text, nativeBundleChecksum.text) }
                        PrimaryButton { objectName: "nativeRollbackRelease"; text: "Rollback"; secondary: true; enabled: !browserSettingsBridge.nativeReleaseRunning && browserSettingsBridge.nativeBinarySource === "managed" && browserSettingsBridge.nativeBinaryStore !== ""; onClicked: browserSettingsBridge.rollbackNativeRelease() }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; text: browserSettingsBridge.nativeReleaseReport; textFormat: Text.PlainText; color: text.indexOf("Blocked") === 0 ? Theme.danger : Theme.muted; font.pixelSize: 12 }
                }
            }
            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Runtime"
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody1.implicitHeight + 100; title: "Execution"; subtitle: "Window and cursor"; icon: "play"; accent: Theme.primary
                    Column { id: sectionBody1; anchors.fill: parent; spacing: 14
                        Text { text: "Execution mode"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { width: parent.width; spacing: 10
                            readonly property bool offersVirtual: root.isCamoufox && Qt.platform.os === "linux"
                            readonly property real part: offersVirtual ? (width - 20) / 3 : (width - 10) / 2
                            ModeButton { width: parent.part; label: "Standard"; active: browserSettingsBridge.headlessMode === "standard"; onClicked: browserSettingsBridge.setHeadlessMode("standard") }
                            ModeButton { width: parent.part; label: "Headless"; active: browserSettingsBridge.headlessMode === "headless"; onClicked: browserSettingsBridge.setHeadlessMode("headless") }
                            ModeButton { width: parent.part; label: "Virtual"; visible: parent.offersVirtual; active: browserSettingsBridge.headlessMode === "virtual"; onClicked: browserSettingsBridge.setHeadlessMode("virtual") }
                        }
                        ToggleRow { label: "Human-like cursor"; hint: "Enable natural mouse movement"; checked: browserSettingsBridge.humanize; onToggled: function(value) { browserSettingsBridge.setHumanizeEnabled(value) } }
                        FormField { visible: root.isCamoufox; width: parent.width; label: "Cursor duration"; placeholder: "Auto"; text: browserSettingsBridge.humanizeDuration; onEditingFinished: browserSettingsBridge.setValue("humanize", text) }
                        Text { visible: !root.isCamoufox; text: "Human preset"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 10) / 2; label: "Default human"; active: browserSettingsBridge.humanPreset === "default"; onClicked: browserSettingsBridge.setValue("human_preset", "default") }
                            ModeButton { width: (parent.width - 10) / 2; label: "Careful human"; active: browserSettingsBridge.humanPreset === "careful"; onClicked: browserSettingsBridge.setValue("human_preset", "careful") }
                        }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Mouse speed"; placeholder: "Auto"; text: browserSettingsBridge.humanMouseSpeed; onEditingFinished: browserSettingsBridge.setValue("human_mouse_speed", text) }
                            FormField { width: (parent.width - 16) / 2; label: "Scroll intensity"; placeholder: "Auto"; text: browserSettingsBridge.humanScrollIntensity; onEditingFinished: browserSettingsBridge.setValue("human_scroll_intensity", parseInt(text || "0")) }
                        }
                        Row { visible: !root.isCamoufox; width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Typing min ms"; placeholder: "Auto"; text: browserSettingsBridge.humanTypingDelayMin; onEditingFinished: browserSettingsBridge.setValue("human_typing_delay_min", parseInt(text || "0")) }
                            FormField { width: (parent.width - 16) / 2; label: "Typing max ms"; placeholder: "Auto"; text: browserSettingsBridge.humanTypingDelayMax; onEditingFinished: browserSettingsBridge.setValue("human_typing_delay_max", parseInt(text || "0")) }
                        }
                        ToggleRow { visible: !root.isCamoufox; label: "Actionability wait"; hint: "Wait visible/enabled/stable before humanized actions"; checked: browserSettingsBridge.humanActionabilityWait; onToggled: function(value) { browserSettingsBridge.setBool("human_actionability_wait", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody5.implicitHeight + 100; title: root.isCamoufox ? "Camoufox Storage" : "Cloak Runtime"; subtitle: root.isCamoufox ? "Profile persistence" : "Persistent context / stealth / backend"; icon: "save"; accent: Theme.primary
                    Column { id: sectionBody5; anchors.fill: parent; spacing: 12
                        ToggleRow { label: "Persistent context"; hint: "Keep browser session data"; checked: browserSettingsBridge.persistentContext; onToggled: function(value) { browserSettingsBridge.setBool("persistent_context", value) } }
                        ToggleRow { visible: root.isCamoufox; label: "Enable cache"; hint: "Camoufox disk/network cache"; checked: browserSettingsBridge.enableCache; onToggled: function(value) { browserSettingsBridge.setBool("enable_cache", value) } }
                        ToggleRow { visible: !root.isCamoufox; label: "Stealth args"; hint: "Use cloakbrowser default stealth args"; checked: browserSettingsBridge.stealthArgs; onToggled: function(value) { browserSettingsBridge.setBool("stealth_args", value) } }
                        FormField { visible: !root.isCamoufox; width: parent.width; label: "Backend"; placeholder: "Auto"; text: browserSettingsBridge.backend; onEditingFinished: browserSettingsBridge.setValue("backend", text) }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Fingerprint"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody2.implicitHeight + 100; title: "Operating systems"; subtitle: "What new profiles claim to run on. Empty = the system of this computer"; icon: "globe"; accent: Theme.success
                    Column { id: sectionBody2; anchors.fill: parent; spacing: 12
                        ToggleRow { label: "Auto"; hint: "Use automatic OS selection"; checked: browserSettingsBridge.osAuto; onToggled: function(value) { if (value) browserSettingsBridge.setOsEnabled("auto", true) } }
                        ToggleRow { label: "Windows"; checked: browserSettingsBridge.osWindows; onToggled: function(value) { browserSettingsBridge.setOsEnabled("windows", value) } }
                        ToggleRow { label: "macOS"; checked: browserSettingsBridge.osMacos; onToggled: function(value) { browserSettingsBridge.setOsEnabled("macos", value) } }
                        ToggleRow { label: "Linux"; checked: browserSettingsBridge.osLinux; onToggled: function(value) { browserSettingsBridge.setOsEnabled("linux", value) } }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody3.implicitHeight + 100; title: "Fingerprint"; subtitle: "What sites learn about the computer"; icon: "globe"; accent: Theme.success
                    Column { id: sectionBody3; anchors.fill: parent; spacing: 14
                        Text { text: "Platform"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Row { width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 20) / 3; label: "Windows"; active: browserSettingsBridge.platform === "windows"; onClicked: browserSettingsBridge.setValue("platform", "windows") }
                            ModeButton { width: (parent.width - 20) / 3; label: "macOS"; active: browserSettingsBridge.platform === "macos"; onClicked: browserSettingsBridge.setValue("platform", "macos") }
                            ModeButton { width: (parent.width - 20) / 3; label: "Linux"; active: browserSettingsBridge.platform === "linux"; onClicked: browserSettingsBridge.setValue("platform", "linux") }
                        }
                        FormField { width: parent.width; label: "Fingerprint seed"; placeholder: "Auto per profile"; text: browserSettingsBridge.fingerprintSeed; onEditingFinished: browserSettingsBridge.setValue("fingerprint_seed", parseInt(text || "0")) }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Platform version"; placeholder: "Auto"; text: browserSettingsBridge.platformVersion; onEditingFinished: browserSettingsBridge.setValue("platform_version", text) }
                            FormField { width: (parent.width - 16) / 2; label: "Brand version"; placeholder: "Auto"; text: browserSettingsBridge.brandVersion; onEditingFinished: browserSettingsBridge.setValue("brand_version", text) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Brand"; placeholder: "Auto / Chrome"; text: browserSettingsBridge.brand; onEditingFinished: browserSettingsBridge.setValue("brand", text) }
                            FormField { width: (parent.width - 16) / 2; label: "Device memory GB"; placeholder: "Auto"; text: browserSettingsBridge.deviceMemory; onEditingFinished: browserSettingsBridge.setValue("device_memory", parseInt(text || "0")) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Storage quota MB"; placeholder: "Auto / 500"; text: browserSettingsBridge.storageQuota; onEditingFinished: browserSettingsBridge.setValue("storage_quota", parseInt(text || "0")) }
                            FormField { width: (parent.width - 16) / 2; label: "WebRTC IP"; placeholder: "auto / IP"; text: browserSettingsBridge.webrtcIp; onEditingFinished: browserSettingsBridge.setValue("webrtc_ip", text) }
                        }
                        ToggleRow { label: "Fingerprint noise"; hint: "Disable only for FPJS troubleshooting"; checked: browserSettingsBridge.fingerprintNoise; onToggled: function(value) { browserSettingsBridge.setBool("fingerprint_noise", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody6.implicitHeight + 100; title: "Window Size"; subtitle: "Empty = chosen for each profile"; icon: "dashboard"; accent: Theme.primary
                    Column { id: sectionBody6; anchors.fill: parent; spacing: 16
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Window width"; text: browserSettingsBridge.windowWidth; onEditingFinished: browserSettingsBridge.setValue("window_width", parseInt(text)) }
                            FormField { width: (parent.width - 16) / 2; label: "Window height"; text: browserSettingsBridge.windowHeight; onEditingFinished: browserSettingsBridge.setValue("window_height", parseInt(text)) }
                        }
                        Row { width: parent.width; spacing: 16
                            FormField { width: (parent.width - 16) / 2; label: "Screen width"; text: browserSettingsBridge.screenWidth; onEditingFinished: browserSettingsBridge.setValue("screen_width", parseInt(text)) }
                            FormField { width: (parent.width - 16) / 2; label: "Screen height"; text: browserSettingsBridge.screenHeight; onEditingFinished: browserSettingsBridge.setValue("screen_height", parseInt(text)) }
                        }
                        PrimaryButton { width: 110; text: "Auto size"; secondary: true; onClicked: { browserSettingsBridge.setValue("window_width", 0); browserSettingsBridge.setValue("window_height", 0); browserSettingsBridge.setValue("screen_width", 0); browserSettingsBridge.setValue("screen_height", 0) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Network"
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody9.implicitHeight + 100; title: "Locale & Timezone"; subtitle: "Empty = taken from the country of the proxy"; icon: "globe"; accent: Theme.primary
                    Column { id: sectionBody9; anchors.fill: parent; spacing: 16
                        Row { width: parent.width; spacing: 10
                            ModeButton { width: (parent.width - 20) / 3; label: "Auto"; active: browserSettingsBridge.locale === "" && browserSettingsBridge.timezone === ""; onClicked: { browserSettingsBridge.setValue("locale", ""); browserSettingsBridge.setValue("timezone", "") } }
                            ModeButton { width: (parent.width - 20) / 3; label: "en-US / NY"; active: browserSettingsBridge.locale === "en-US"; onClicked: { browserSettingsBridge.setValue("locale", "en-US"); browserSettingsBridge.setValue("timezone", "America/New_York") } }
                            ModeButton { width: (parent.width - 20) / 3; label: "ru-RU / Moscow"; active: browserSettingsBridge.locale === "ru-RU"; onClicked: { browserSettingsBridge.setValue("locale", "ru-RU"); browserSettingsBridge.setValue("timezone", "Europe/Moscow") } }
                        }
                        FormField { width: parent.width; label: "Locale override"; placeholder: "Auto / en-US"; text: browserSettingsBridge.locale; onEditingFinished: browserSettingsBridge.setValue("locale", text) }
                        FormField { width: parent.width; label: "Timezone override"; placeholder: "Auto / America/New_York"; text: browserSettingsBridge.timezone; onEditingFinished: browserSettingsBridge.setValue("timezone", text) }
                        ToggleRow { visible: !root.isCamoufox; label: "GeoIP locale/timezone"; hint: "Match timezone and locale to proxy IP"; checked: browserSettingsBridge.geoip; onToggled: function(value) { browserSettingsBridge.setBool("geoip", value) } }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody10.implicitHeight + 100; title: "Proxy & Protocol"; subtitle: "WebRTC, proxy bypass and HTTP/2"; icon: "network"; accent: Theme.success
                    Column { id: sectionBody10; anchors.fill: parent; spacing: 14
                        FormField { visible: !root.isCamoufox; width: parent.width; label: "WebRTC IP"; placeholder: "auto / explicit IP / empty"; text: browserSettingsBridge.webrtcIp; onEditingFinished: browserSettingsBridge.setValue("webrtc_ip", text) }
                        FormField { visible: !root.isCamoufox; width: parent.width; label: "Proxy bypass"; placeholder: ".google.com,localhost"; text: browserSettingsBridge.proxyBypass; onEditingFinished: browserSettingsBridge.setValue("proxy_bypass", text) }
                        ToggleRow { label: "Disable HTTP/2"; hint: "Only for sites that challenge fresh sessions"; checked: browserSettingsBridge.disableHttp2; onToggled: function(value) { browserSettingsBridge.setBool("disable_http2", value) } }
                        ToggleRow { visible: root.isCamoufox; label: "Block WebRTC"; checked: browserSettingsBridge.blockWebrtc; onToggled: function(value) { browserSettingsBridge.setBool("block_webrtc", value) } }
                    }
                }
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody11.implicitHeight + 100; title: "Camoufox Protection"; subtitle: "Rendering/network restrictions"; icon: "zap"; accent: Theme.warning
                    Column { id: sectionBody11; anchors.fill: parent; spacing: 12
                        ToggleRow { label: "Block images"; checked: browserSettingsBridge.blockImages; onToggled: function(value) { browserSettingsBridge.setBool("block_images", value) } }
                        ToggleRow { label: "Disable COOP"; checked: browserSettingsBridge.disableCoop; onToggled: function(value) { browserSettingsBridge.setBool("disable_coop", value) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Context"
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: 350; title: root.isCamoufox ? "Camoufox Navigator" : "CloakBrowser Navigator"; subtitle: root.isCamoufox ? "navigator_overrides + Accept-Language" : "Chromium context options"; icon: "user"; accent: Theme.primary
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        RowLayout { Layout.fillWidth: true; spacing: 12
                            FormField { Layout.fillWidth: true; Layout.preferredHeight: 62; label: "User Agent"; placeholder: "Auto"; text: browserSettingsBridge.userAgent; onEditingFinished: browserSettingsBridge.setValue("user_agent", text) }
                            PrimaryButton { text: "Auto UA"; secondary: true; Layout.preferredWidth: 110; Layout.alignment: Qt.AlignBottom; onClicked: browserSettingsBridge.setValue("user_agent", "") }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ToggleRow { Layout.fillWidth: true; label: "Ignore HTTPS"; checked: browserSettingsBridge.ignoreHttpsErrors; onToggled: function(value) { browserSettingsBridge.setBool("ignore_https_errors", value) } }
                            ToggleRow { Layout.fillWidth: true; label: "JavaScript"; checked: browserSettingsBridge.javaScriptEnabled; onToggled: function(value) { browserSettingsBridge.setBool("java_script_enabled", value) } }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ToggleRow { Layout.fillWidth: true; label: "Bypass CSP"; checked: browserSettingsBridge.bypassCsp; onToggled: function(value) { browserSettingsBridge.setBool("bypass_csp", value) } }
                            ToggleRow { Layout.fillWidth: true; label: "Downloads"; checked: browserSettingsBridge.acceptDownloads; onToggled: function(value) { browserSettingsBridge.setBool("accept_downloads", value) } }
                        }
                        RowLayout { Layout.fillWidth: true; spacing: 16
                            FormField { Layout.fillWidth: true; Layout.preferredHeight: 62; label: "CPU cores"; text: browserSettingsBridge.cpuCores; onEditingFinished: browserSettingsBridge.setValue("hardware_concurrency", parseInt(text)) }
                            PrimaryButton { text: "Auto CPU"; secondary: true; Layout.preferredWidth: 110; Layout.alignment: Qt.AlignBottom; onClicked: browserSettingsBridge.setValue("hardware_concurrency", 0) }
                        }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: 500; title: "Headers & Permissions"; subtitle: "Sent with every request and granted to every site"; icon: "check"; accent: Theme.warning
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; fieldHeight: 190; label: "Extra HTTP headers JSON"; placeholder: "{\n  \"DNT\": \"1\"\n}"; text: browserSettingsBridge.extraHttpHeadersText; onEditingFinished: browserSettingsBridge.setValue("extra_http_headers", text) }
                        MultiField { width: parent.width; fieldHeight: 160; label: "Permissions"; placeholder: "geolocation\nnotifications\ncamera\nmicrophone"; text: browserSettingsBridge.permissionsText; onEditingFinished: browserSettingsBridge.setValue("permissions", text) }
                        FormField { Layout.fillWidth: true; label: "Storage state path"; placeholder: "state.json"; text: browserSettingsBridge.storageStatePath; onEditingFinished: browserSettingsBridge.setValue("storage_state_path", text) }
                    }
                }
                SettingsSection { Layout.fillWidth: true; Layout.preferredHeight: root.isCamoufox ? 350 : 500; title: root.isCamoufox ? "Camoufox WebGL" : "CloakBrowser GPU"; subtitle: root.isCamoufox ? "Validated webgl_config pair" : "Fingerprint GPU launch args"; icon: "settings"; accent: Theme.success
                    ColumnLayout { anchors.fill: parent; spacing: 16
                        FormField { Layout.fillWidth: true; label: "WebGL / GPU vendor"; placeholder: "Auto"; text: browserSettingsBridge.webglVendor; onEditingFinished: browserSettingsBridge.setValue("webgl_vendor", text) }
                        FormField { Layout.fillWidth: true; label: "WebGL / GPU renderer"; placeholder: "Auto"; text: browserSettingsBridge.webglRenderer; onEditingFinished: browserSettingsBridge.setValue("webgl_renderer", text) }
                        RowLayout { Layout.fillWidth: true; spacing: 10
                            ModeButton { Layout.fillWidth: true; label: "Auto GPU"; active: browserSettingsBridge.webglVendor === "" && browserSettingsBridge.webglRenderer === ""; onClicked: { browserSettingsBridge.setValue("webgl_vendor", ""); browserSettingsBridge.setValue("webgl_renderer", "") } }
                            ModeButton { visible: !root.isCamoufox; Layout.fillWidth: true; label: "NVIDIA"; active: browserSettingsBridge.webglVendor.indexOf("NVIDIA") >= 0; onClicked: { browserSettingsBridge.setValue("webgl_vendor", "NVIDIA Corporation"); browserSettingsBridge.setValue("webgl_renderer", "NVIDIA GeForce RTX") } }
                            ModeButton { visible: !root.isCamoufox; Layout.fillWidth: true; label: "Intel"; active: browserSettingsBridge.webglVendor.indexOf("Intel") >= 0; onClicked: { browserSettingsBridge.setValue("webgl_vendor", "Intel Inc."); browserSettingsBridge.setValue("webgl_renderer", "Intel Iris OpenGL Engine") } }
                        }
                        RowLayout { visible: !root.isCamoufox; Layout.fillWidth: true; spacing: 10
                            ModeButton { Layout.fillWidth: true; label: "Auto"; active: browserSettingsBridge.colorScheme === ""; onClicked: browserSettingsBridge.setValue("color_scheme", "") }
                            ModeButton { Layout.fillWidth: true; label: "Light"; active: browserSettingsBridge.colorScheme === "light"; onClicked: browserSettingsBridge.setValue("color_scheme", "light") }
                            ModeButton { Layout.fillWidth: true; label: "Dark"; active: browserSettingsBridge.colorScheme === "dark"; onClicked: browserSettingsBridge.setValue("color_scheme", "dark") }
                        }
                        ToggleRow { visible: root.isCamoufox; width: parent.width; label: "Block WebGL"; checked: browserSettingsBridge.blockWebgl; onToggled: function(value) { browserSettingsBridge.setBool("block_webgl", value) } }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Storage"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody12.implicitHeight + 100; title: "Fonts and add-on folders"; subtitle: "To add from a store, use the Extensions page"; icon: "plus"; accent: Theme.primary
                    Column { id: sectionBody12; anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; label: "Fonts"; placeholder: "One font per line"; text: browserSettingsBridge.fontsText; onEditingFinished: browserSettingsBridge.setValue("fonts", text) }
                        MultiField { width: parent.width; label: "Addons"; placeholder: "Path or addon id per line"; text: browserSettingsBridge.addonsText; onEditingFinished: browserSettingsBridge.setValue("addons", text) }
                        MultiField { width: parent.width; label: "Exclude addons"; placeholder: "Addon ids to exclude"; text: browserSettingsBridge.excludeAddonsText; onEditingFinished: browserSettingsBridge.setValue("exclude_addons", text) }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody13.implicitHeight + 100; title: "Extension folders and launch options"; subtitle: "To add from a store, use the Extensions page"; icon: "settings"; accent: Theme.success
                    Column { id: sectionBody13; anchors.fill: parent; spacing: 16
                        MultiField { width: parent.width; label: "Extension paths"; placeholder: "One extension path per line"; text: browserSettingsBridge.extensionPathsText; onEditingFinished: browserSettingsBridge.setValue("extension_paths", text) }
                    }
                }
            }

            GridLayout {
                width: parent.width; columns: 1; columnSpacing: 18; rowSpacing: 18
                visible: !root.isNative && root.tab === "Advanced"
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody14.implicitHeight + 100; title: "Navigator Overrides"; subtitle: "Raw Camoufox navigator_overrides JSON"; icon: "user"; accent: Theme.primary
                    Column { id: sectionBody14; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 250; label: "navigator_overrides JSON"; placeholder: "{\n  \"platform\": \"Win32\",\n  \"languages\": [\"en-US\", \"en\"]\n}"; text: browserSettingsBridge.navigatorOverridesText; onEditingFinished: browserSettingsBridge.setValue("navigator_overrides", text) }
                    }
                }
                SettingsSection { visible: root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody15.implicitHeight + 100; title: "Window Overrides"; subtitle: "Raw Camoufox window_overrides JSON"; icon: "dashboard"; accent: Theme.success
                    Column { id: sectionBody15; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 250; label: "window_overrides JSON"; placeholder: "{\n  \"screen\": {\"availWidth\": 1920}\n}"; text: browserSettingsBridge.windowOverridesText; onEditingFinished: browserSettingsBridge.setValue("window_overrides", text) }
                    }
                }
                SettingsSection { visible: !root.isCamoufox; Layout.fillWidth: true; Layout.alignment: Qt.AlignTop; Layout.preferredHeight: sectionBody16.implicitHeight + 100; title: "Raw Launch Arguments"; subtitle: "One Chromium/Cloak flag per line"; icon: "settings"; accent: Theme.primary
                    Column { id: sectionBody16; anchors.fill: parent; spacing: 12
                        MultiField { width: parent.width; fieldHeight: 310; label: "Launch arguments"; placeholder: "--fingerprint-noise=false\n--disable-http2"; text: browserSettingsBridge.launchArgsText; onEditingFinished: browserSettingsBridge.setValue("launch_args", text) }
                    }
                }
            }
        }
    }

    ConfirmDialog { id: resetDialog }
}
