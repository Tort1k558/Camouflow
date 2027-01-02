import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import theme 1.0
import "../components"

Item {
    id: root
    clip: true
    property string editingId: ""
    property string editingEngine: "camoufox"
    property var glintDevice: ({})
    readonly property var engines: ["native", "camoufox", "cloakbrowser"]
    readonly property var engineNotes: [profilesBridge.hasVideoCard ? qsTr("Current Chrome inside. Best to start with") : qsTr("Current Chrome inside, but sites see that this computer has no video card"), qsTr("Firefox inside, an older version"), profilesBridge.hasVideoCard ? qsTr("Chrome inside, an older version") : qsTr("Chrome inside, an older version. Best for a server")]
    property var contextActions: ({})
    property string editingProfile: ""
    property string contextProfile: ""
    property bool teamNotes: false
    readonly property var labelValues: ["", "new", "warming", "ready", "check", "blocked"]
    property string profileSettingsTab: "profile"
    property var loadedTabs: ({})
    property bool cookiesLoading: false
    property var proxyChoices: []
    Connections {
        target: profilesBridge
        function onModelChanged() { root.contextActions = profilesBridge.actionState(root.contextProfile) }
        function onProfileMade(name) { root.openProfileModal(name); if (profileDialog.visible) editName.take() }
        function onProfileSaved(name) { if (name === root.editingProfile) profileDialog.close() }
        function onProfilesImportFinished(remaining) {
            importLines.text = remaining
            if (!remaining) importDialog.close()
        }
        function onProxyChecked(proxy, report) { if (proxy === root.proxyText()) root.proxyReport = report }
        function onCookiesLoaded(name, payload, error) {
            if (name !== root.editingProfile || !root.cookiesLoading) return
            root.cookiesLoading = false
            if (error) { appState.notify(error); root.loadedTabs.cookies = false }
            else profileCookiesJson.text = payload
        }
    }

    function openProfileModal(profileName) {
        var data = profilesBridge.getProfile(profileName, "")
        if (!data.name) { appState.notify(qsTr("Profile is unavailable; refresh the list")); return }
        editingEngine = data.engine
        editingId = data.id || ""
        editingProfile = profileName
        editName.text = data.name || profileName
        editStage.text = data.stage || ""
        editNote.text = data.note || ""; editStartPages.text = data.start_pages || ""
        teamNotes = data.team_notes === true
        editLabel.currentIndex = Math.max(0, labelValues.indexOf(data.label || ""))
        loadedTabs = ({})
        cookiesLoading = false
        proxyChoices = profilesBridge.proxyOptions()
        editProxyChoice.currentIndex = 0
        editProxy.text = data.proxy_url || ""
        editLocale.text = data.locale || ""
        editTimezone.text = data.timezone || ""
        editUserAgent.text = data.user_agent || ""
        editWebgl.text = data.webgl_vendor || ""
        editCpu.text = data.hardware_concurrency || ""
        ownExtensions = data.own_extensions === true
        extensionRows = data.extensions || []
        glintDevice = profilesBridge.glintDevice(profileName)
        profileSettingsTab = "profile"
        proxyReport = ({})
        formError = ""
        profileDialog.open()
    }
    function openProfileTab(profileName, tab) {
        if (profileName && profileName !== editingProfile) {
            openProfileModal(profileName)
        } else if (!profileDialog.visible) {
            profileDialog.open()
        }
        profileSettingsTab = tab
        formError = ""
        profileFlick.contentY = 0
        if (loadedTabs[tab]) return
        loadedTabs[tab] = true
        if (tab === "variables") { profileVarsJson.text = profilesBridge.getProfileVariables(editingProfile); twoFactorSecret.text = twoFactorBridge.secretIn(profileVarsJson.text) }
        if (tab === "cookies") { profileCookiesJson.text = ""; cookiesLoading = true; profilesBridge.loadCookies(editingProfile) }
        if (tab === "browser") profileBrowserSettingsJson.text = profilesBridge.getProfileBrowserSettingsJson(editingProfile, root.editingEngine)
    }
    function openVariablesModal(profileName) {
        openProfileTab(profileName, "variables")
    }
    function openMany(names) {
        var bare = profilesBridge.openWithoutProxy(names)
        if (!bare) { profilesBridge.startProfiles(names); return }
        manyConfirm.ask(qsTr("Profiles without a proxy: ") + bare + qsTr(". Sites will see one address for all of them, this computer's, and can connect the accounts. For accounts of one site give each profile its own proxy. Nothing has been opened yet."),
            function() { profilesBridge.allowWithoutProxy(); profilesBridge.startProfiles(names) }, qsTr("Open anyway"))
    }
    function openCookiesModal(profileName) {
        openProfileTab(profileName, "cookies")
    }
    function openBrowserOverridesModal(profileName) {
        openProfileTab(profileName, "browser")
    }
    function openTagsModal() {
        settingsBridge.refresh()
        tagName.text = ""
        tagsDialog.open()
    }

    component ProfileTab: Rectangle {
        id: profileTab
        property string title: qsTr("Tab")
        property string tabId: "profile"
        readonly property bool active: root.profileSettingsTab === tabId
        width: parent ? parent.width : 170
        height: 36
        radius: Theme.radiusSm
        color: active ? Theme.primary : tabHover.hovered ? Theme.subtle : "transparent"
        activeFocusOnTab: true
        border.width: activeFocus ? 2 : 0; border.color: Theme.primaryInk
        Accessible.role: Accessible.PageTab
        Accessible.name: title
        Keys.onSpacePressed: root.openProfileTab(root.editingProfile, profileTab.tabId)
        HoverHandler { id: tabHover; cursorShape: Qt.PointingHandCursor }
        Text { x: 12; anchors.verticalCenter: parent.verticalCenter; text: profileTab.title; color: profileTab.active ? Theme.primaryText : Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
        TapHandler { onTapped: root.openProfileTab(root.editingProfile, profileTab.tabId) }
    }
    readonly property string engineLabel: editingEngine === "native" ? "Glint" : editingEngine === "cloakbrowser" ? "CloakBrowser" : "Camoufox"
    property var proxyReport: ({})
    property bool ownExtensions: false
    property var extensionRows: []
    readonly property string keptOut: editProxyChoice.currentIndex > 0 || editProxy.text.trim() !== "" ? extensionRows.filter(function(row) { return row.used && row.changesProxy }).map(function(row) { return row.name }).join(", ") : ""
    function useExtension(id, used) {
        extensionRows = extensionRows.map(function(row) { return row.id === id ? {id: row.id, name: row.name, used: used, changesProxy: row.changesProxy} : row })
    }
    property string formError: ""
    function proxyText() {
        var choice = proxyChoices[editProxyChoice.currentIndex] || {}
        return (editProxyChoice.currentIndex > 0 ? choice.value || "" : editProxy.text).trim()
    }
    function saveSection() {
        formError = ""
        if (profileSettingsTab === "variables") return profilesBridge.saveProfileVariables(editingProfile, profileVarsJson.text)
        if (profileSettingsTab === "browser") return profilesBridge.saveProfileBrowserSettingsJson(editingProfile, editingEngine, profileBrowserSettingsJson.text)
        if (profileSettingsTab === "cookies") return saveCookieDraft()
        var choice = proxyChoices[editProxyChoice.currentIndex] || {}
        var form = JSON.stringify({
            name: editName.text, stage: editStage.text, note: editNote.text, label: labelValues[editLabel.currentIndex], engine: editingEngine,
            pool: choice.pool || "", proxy: editProxyChoice.currentIndex > 0 ? choice.value : editProxy.text,
            start_pages: editStartPages.text, locale: editLocale.text, timezone: editTimezone.text, user_agent: editUserAgent.text,
            webgl_vendor: editWebgl.text, hardware_concurrency: editCpu.text,
            extension_choice: ownExtensions ? extensionRows.filter(function(row) { return row.used }).map(function(row) { return row.id }) : null
        })
        formError = profilesBridge.profileFormError(form)
        if (formError === "") profilesBridge.saveProfileForm(editingProfile, form)
    }

    Component.onCompleted: profilesBridge.setSearch("")
    function confirmDeleteMany(names) {
        confirmDialog.ask(qsTr("Delete ") + (names.length === 1 ? qsTr("1 profile") : language.counted(names.length, "profile", language.current)) + (appState.cloudEnabled ? qsTr("? They disappear for the whole team. This action cannot be undone.") : qsTr("? They can be restored with their cookies for 30 days: More ways to add, Deleted profiles.")), function() { profilesBridge.deleteProfiles(names); operationsBridge.clearSelection() })
    }
    function confirmClearCache(names) {
        confirmDialog.ask(qsTr("Clear the cache? Sign-ins and tabs stay, but sites are downloaded again. With a proxy that is paid by traffic, the next visits cost several times more."),
            function() { profilesBridge.clearCache(names) }, qsTr("Clear cache"))
    }
    function confirmBrowser(names, engine) {
        confirmDialog.ask(engine === "native" ? qsTr("Move to Glint? Sign-ins, open tabs, proxy and tasks go along. Saved passwords and history stay in the previous browser, and so does the data of extensions in Camoufox, for example of a crypto wallet: have its recovery phrase at hand. A few sites may ask to sign in again. Sites will see another computer: try one profile first. Nothing is deleted, and you can go back.")
            : qsTr("Go back to the previous browser? Cookies with sign-ins and open tabs go along. Sites will see another computer, and some may ask you to confirm the sign-in."),
            function() { profilesBridge.changeBrowser(names, engine) }, engine === "native" ? qsTr("Move to Glint") : qsTr("Go back"))
    }
    function confirmDelete(name) {
        confirmDialog.ask(qsTr('Delete profile "') + name + '"? ' + (appState.cloudEnabled ? qsTr("This action cannot be undone.") : qsTr("It can be restored with its cookies for 30 days: More ways to add, Deleted profiles.")), function() { profilesBridge.deleteProfile(name) })
    }
    function saveCookieDraft() {
        var target = root.editingProfile
        var draft = profileCookiesJson.text
        var clearAll = false
        try {
            var parsed = JSON.parse(draft)
            clearAll = Array.isArray(parsed) && parsed.length === 0
        } catch (error) {
            profilesBridge.saveProfileCookiesJson(target, draft)
            return
        }
        if (clearAll) confirmDialog.ask(qsTr('Clear ALL cookies for local profile "') + target + '"?',
            function() { profilesBridge.saveProfileCookiesJson(target, draft) }, qsTr("Clear cookies"))
        else profilesBridge.saveProfileCookiesJson(target, draft)
    }
    ConfirmDialog { id: confirmDialog }
    ConfirmDialog { id: manyConfirm; objectName: "manyConfirm"; destructive: false }
    MoveOutDialog { id: moveOutDialog }
    FolderDialog { id: moveBackFolder; title: qsTr("Folder with the archives"); onAccepted: computerMoveBridge.restore(selectedFolder.toString()) }
    PlainMenu {
        id: selectedActionsMenu
        parent: selectedActionsButton; y: selectedActionsButton.height
        PlainMenuItem { objectName: "syncItem"; visible: !selectionBar.wide && root.chosen.length > 1; text: qsTr("Synchronize"); enabled: profilesBridge.canRun && !syncBridge.active; onTriggered: syncDialog.openFor(root.chosen) }
        PlainMenuItem { objectName: "arrangeItem"; visible: root.chosen.length > 1; text: qsTr("Windows side by side"); onTriggered: syncBridge.arrange(root.chosen) }
        PlainMenuItem { objectName: "runItem"; visible: !selectionBar.wide; text: qsTr("Run scenario"); enabled: scenariosBridge.canRun; onTriggered: appState.setPage("ScenarioRuns") }
        PlainMenuItem { objectName: "visitItem"; text: qsTr("Warm up: visit sites"); enabled: scenariosBridge.canRun; onTriggered: visitDialog.openFor(root.chosen) }
        PlainMenuItem { text: qsTr("Schedule scenario"); enabled: scenariosBridge.canRun; onTriggered: appState.setPage("ScenarioRuns") }
        PlainMenuSeparator {}
        PlainMenuItem { objectName: "glintItem"; text: qsTr("Move to Glint"); visible: !appState.cloudEnabled; enabled: profilesBridge.canManage && !profilesBridge.busy; onTriggered: root.confirmBrowser(root.chosen, "native") }
        PlainMenuItem { objectName: "cacheItem"; text: qsTr("Clear cache"); enabled: profilesBridge.canRun && !profilesBridge.busy; onTriggered: root.confirmClearCache(root.chosen) }
        PlainMenuSeparator {}
        PlainMenuItem { objectName: "moveOutItem"; text: qsTr("Move to another computer"); visible: !appState.cloudEnabled; enabled: !operationsBridge.busy; onTriggered: moveOutDialog.openFor(root.chosen) }
        PlainMenuItem { text: appState.cloudEnabled ? qsTr("Profile archive (local only)") : qsTr("Full profile archive"); enabled: !appState.cloudEnabled; onTriggered: { profileActions.mode = "backup"; profileActionsDialog.open() } }
    }
    WorkspaceDialog {
        id: profileActionsDialog
        objectName: "profileActionsDialog"
        anchors.centerIn: Overlay.overlay
        width: Math.min(880, root.width - 48); height: Math.min(profileActions.contentHeight + 110, root.height - 48)
        title: profileActions.mode === "restore" ? qsTr("Restore profile archive") : qsTr("Profile archives")
        contentItem: ProfileActionsPanel { id: profileActions; objectName: "profileActionsPanel" }
        footer: Item {
            height: 56
            PrimaryButton { text: qsTr("Close"); secondary: true; anchors.right: parent.right; anchors.rightMargin: 20; onClicked: profileActionsDialog.close() }
        }
    }

    readonly property var chosen: operationsBridge.selectedProfiles === "" ? [] : operationsBridge.selectedProfiles.split("\n")
    function toggleAll(selected) {
        operationsBridge.selectProfiles(profilesBridge.visibleNames(), selected)
    }
    PlainMenu {
        id: moreMenu
        parent: moreButton; y: moreButton.height
        PlainMenuItem { objectName: "moveInItem"; text: qsTr("Move from another browser"); enabled: importButtonState.allowed; onTriggered: moveInDialog.openNew() }
        PlainMenuItem { text: qsTr("Create several profiles"); enabled: importButtonState.allowed; onTriggered: batchDialog.openNew() }
        PlainMenuItem { text: qsTr("Import account list"); enabled: importButtonState.allowed; onTriggered: importDialog.open() }
        PlainMenuItem { text: appState.cloudEnabled ? qsTr("Restore archive (local workspace only)") : qsTr("Restore archive"); enabled: importButtonState.allowed && !appState.cloudEnabled; onTriggered: { profileActions.mode = "restore"; profileActionsDialog.open() } }
        PlainMenuItem { objectName: "moveBackItem"; text: qsTr("Restore from a folder"); visible: !appState.cloudEnabled; enabled: importButtonState.allowed && !operationsBridge.busy; onTriggered: moveBackFolder.open() }
        PlainMenuItem { text: qsTr("Deleted profiles"); visible: !appState.cloudEnabled; onTriggered: trashDialog.open() }
        PlainMenuSeparator {}
        PlainMenuItem { text: qsTr("Shared variables"); onTriggered: variablesDialog.open() }
        PlainMenuItem { text: qsTr("Tag presets"); enabled: importButtonState.allowed; onTriggered: root.openTagsModal() }
    }
    TrashDialog { id: trashDialog }
    HistoryDialog { id: historyDialog }
    BulkEditDialog { id: bulkEditDialog }
    ProfileCheckDialog { id: profileCheckDialog }
    Connections { target: profilesBridge; function onHealthChecked(result) { profileCheckDialog.show(result) } }
    ConfirmDialog { id: deviceConfirm; objectName: "deviceConfirm" }
    Connections { target: sharedIpBridge; function onSettingsWanted(name) { root.openProfileModal(name) } }
    Connections { target: proxyTroubleBridge; function onSettingsWanted(name) { root.openProfileModal(name) } }
    SyncDialog { id: syncDialog }
    SyncTextsDialog { id: syncTextsDialog }
    MoveInDialog { id: moveInDialog; Component.onCompleted: Qt.callLater(function() { if (moveBridge.take()) moveInDialog.openNew() }) }
    Connections { target: moveBridge; function onAsked() { Qt.callLater(function() { if (moveBridge.take()) moveInDialog.openNew() }) } }
    VisitSitesDialog { id: visitDialog }
    QtObject { id: importButtonState; readonly property bool allowed: profilesBridge.canManage && !profilesBridge.busy }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader { Layout.fillWidth: true; height: 64; title: qsTr("Profiles"); subtitle: qsTr("Each profile keeps its own cookies, fingerprint and proxy") }
            PrimaryButton { id: moreButton; objectName: "profilesMore"; visible: profilesBridge.canManage; text: qsTr("More ways to add"); secondary: true; onClicked: moreMenu.open() }
            PlainComboBox {
                id: newProfileEngine
                objectName: "newProfileEngine"
                visible: profilesBridge.canManage  // an operator only opens profiles
                Layout.preferredWidth: 150
                model: ["Glint", "Camoufox", "CloakBrowser"]
                notes: root.engineNotes
                currentIndex: root.engines.indexOf(browserSettingsBridge.engine)
                Accessible.name: qsTr("New profile engine")
                enabled: profilesBridge.canManage && !profilesBridge.busy
            }
            PrimaryButton { objectName: "newProfile"; visible: profilesBridge.canManage; text: qsTr("New Profile"); icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: profilesBridge.createProfile(root.engines[newProfileEngine.currentIndex]) }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 42; spacing: 10
            visible: root.chosen.length === 0
            SearchBox { id: search; Layout.preferredWidth: 340; Layout.preferredHeight: 40; placeholder: qsTr("Search profiles, tags, notes or proxies"); onTextChanged: profilesBridge.setSearch(text) }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: 34
                orientation: ListView.Horizontal
                spacing: 6
                clip: true
                model: profilesBridge.stagesModel
                delegate: Rectangle {
                    width: tagText.width + 24
                    height: 34
                    radius: 17
                    color: model.selected ? Theme.sidebar : tagMouse.containsMouse ? Theme.subtle : "transparent"
                    border.color: model.selected ? Theme.sidebar : Theme.border
                    Text {
                        id: tagText
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: (model.name === "All tags" || model.name === "No tag" ? language.shown(model.name, language.current) : model.name) + "  " + model.count
                        color: model.selected ? Theme.sidebarText : Theme.muted
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                    }
                    MouseArea { id: tagMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: profilesBridge.setStageFilter(model.name) }
                }
            }
        }
        Rectangle {
            objectName: "glintBlocked"
            visible: glintBridge.unreachable && !glintBridge.installed
            Layout.fillWidth: true; Layout.preferredHeight: glintBlockedWords.implicitHeight + 28
            radius: Theme.radiusSm; color: Theme.card; border.color: Theme.danger
            ColumnLayout {
                id: glintBlockedWords
                x: 16; y: 14; width: parent.width - 32; spacing: 6
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; text: qsTr("The Glint browser could not be downloaded, so its profiles do not open yet") }
                GlintAnotherWay { Layout.fillWidth: true }
            }
        }
        Rectangle {
            objectName: "moveHint"
            visible: glintBridge.installed && profilesBridge.oldBrowserProfiles > 0 && root.chosen.length === 0 && !syncBridge.active
            Layout.fillWidth: true; Layout.preferredHeight: moveHintWords.implicitHeight + 24
            radius: Theme.radiusSm; color: Theme.selection; border.color: Theme.border
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 10; spacing: 12
                Text {
                    id: moveHintWords
                    Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13
                    text: qsTr("Profiles made in Camoufox and CloakBrowser can go to Glint, our main browser, with their sign-ins: the menu ··· of a profile, Move to Glint. They also keep working as they are.")
                }
                PrimaryButton { objectName: "moveHintClose"; Layout.preferredHeight: 32; text: qsTr("Got it"); secondary: true; onClicked: profilesBridge.closeMoveHint() }
            }
        }
        Rectangle {
            objectName: "syncBar"
            Layout.fillWidth: true; Layout.preferredHeight: syncWords.implicitHeight + 20
            visible: syncBridge.active
            radius: Theme.radiusSm; color: Theme.selection; border.color: Theme.primary
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 8; spacing: 12
                Column {
                    id: syncWords
                    Layout.fillWidth: true; spacing: 3
                    Text { width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold
                        text: syncBridge.busy ? qsTr("Preparing the windows…") : qsTr("Work in ") + syncBridge.lead + qsTr(". Repeating: ") + language.counted(syncBridge.followers, "profile", language.current) }
                    Text { width: parent.width; visible: syncBridge.note !== ""; textFormat: Text.PlainText; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: language.shown(syncBridge.note, language.current) }
                    Repeater {
                        model: syncBridge.problems
                        delegate: Text { required property var modelData; width: syncWords.width; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.danger; font.pixelSize: 12; text: modelData.name + ": " + language.shown(modelData.text, language.current) }
                    }
                }
                PrimaryButton { objectName: "syncTexts"; Layout.preferredHeight: 32; text: qsTr("Different texts"); secondary: true; enabled: !syncBridge.busy; onClicked: syncTextsDialog.openNow() }
                PrimaryButton { objectName: "syncArrange"; Layout.preferredHeight: 32; text: qsTr("Windows side by side"); secondary: true; enabled: !syncBridge.busy; onClicked: syncBridge.arrange([]) }
                PrimaryButton { objectName: "syncStop"; Layout.preferredHeight: 32; text: qsTr("Stop"); icon: "stop"; secondary: true; onClicked: syncBridge.stop() }
            }
        }
        Rectangle {
            id: selectionBar
            objectName: "profileSelectionBar"
            readonly property bool wide: width >= 1040  // otherwise two long buttons wait in the menu More
            Layout.fillWidth: true; Layout.preferredHeight: 42
            visible: root.chosen.length > 0
            radius: Theme.radiusSm; color: Theme.sidebar
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 5; spacing: 6
                Text { Layout.fillWidth: true; text: qsTr("Selected: ") + root.chosen.length; color: Theme.sidebarText; font.pixelSize: 13; font.weight: Font.DemiBold }
                PrimaryButton { objectName: "openSelected"; Layout.preferredHeight: 32; text: qsTr("Open"); icon: "play"; enabled: profilesBridge.canRun; onClicked: root.openMany(root.chosen) }
                PrimaryButton { objectName: "stopSelected"; Layout.preferredHeight: 32; text: qsTr("Stop"); icon: "stop"; secondary: true; onClicked: profilesBridge.stopProfiles(root.chosen) }
                PrimaryButton { objectName: "syncSelected"; visible: selectionBar.wide && root.chosen.length > 1; Layout.preferredHeight: 32; text: qsTr("Synchronize"); secondary: true; enabled: profilesBridge.canRun && !syncBridge.active; onClicked: syncDialog.openFor(root.chosen) }
                PrimaryButton { objectName: "runSelected"; visible: selectionBar.wide; Layout.preferredHeight: 32; text: qsTr("Run scenario"); secondary: true; enabled: scenariosBridge.canRun; onClicked: appState.setPage("ScenarioRuns") }
                PrimaryButton { objectName: "tagSelected"; Layout.preferredHeight: 32; text: qsTr("Tag"); secondary: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: bulkEditDialog.openFor("tag", root.chosen) }
                PrimaryButton { objectName: "proxySelected"; Layout.preferredHeight: 32; text: qsTr("Proxy"); secondary: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: bulkEditDialog.openFor("proxy", root.chosen) }
                PrimaryButton { objectName: "deleteSelected"; Layout.preferredHeight: 32; text: qsTr("Delete"); secondary: true; enabled: (appState.cloudEnabled ? profilesBridge.canAdmin : profilesBridge.canManage) && !profilesBridge.busy; onClicked: root.confirmDeleteMany(root.chosen.slice()) }
                PrimaryButton { id: selectedActionsButton; Layout.preferredHeight: 32; text: qsTr("More"); secondary: true; onClicked: selectedActionsMenu.open() }
                PrimaryButton { objectName: "clearSelection"; Layout.preferredHeight: 32; text: qsTr("Clear selection"); secondary: true; onClicked: operationsBridge.clearSelection() }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: Theme.radius
            color: Theme.card
            border.color: Theme.border
            clip: true
            Item {
                id: tableHeader
                x: 1; y: 1; width: parent.width - 2; height: 38
                visible: profileList.count > 0
                ProfileColumns { id: headerColumns; available: tableHeader.width }
                component Heading: Text { color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: headerColumns.spacing
                    PlainCheckBox {
                        objectName: "selectAllProfiles"
                        Layout.preferredWidth: headerColumns.check
                        tristate: true
                        checkState: root.chosen.length === 0 ? Qt.Unchecked : root.chosen.length >= profileList.count ? Qt.Checked : Qt.PartiallyChecked
                        nextCheckState: function() { return checkState === Qt.Checked ? Qt.Unchecked : Qt.Checked }
                        Accessible.name: qsTr("Select all shown profiles")
                        onClicked: {
                            root.toggleAll(checkState === Qt.Checked)
                            checkState = Qt.binding(function() { return root.chosen.length === 0 ? Qt.Unchecked : root.chosen.length >= profileList.count ? Qt.Checked : Qt.PartiallyChecked })
                        }
                    }
                    Heading { Layout.fillWidth: true; Layout.minimumWidth: 110; text: qsTr("Name") }
                    Heading { Layout.preferredWidth: headerColumns.browser; text: qsTr("Browser") }
                    Heading { Layout.preferredWidth: headerColumns.proxy; text: qsTr("Proxy") }
                    Heading { visible: headerColumns.health > 0; Layout.preferredWidth: headerColumns.health; text: qsTr("Health") }
                    Heading { Layout.preferredWidth: headerColumns.status; text: qsTr("Status") }
                    Heading { Layout.preferredWidth: headerColumns.actions; text: language.counted(profileList.count, "profile", language.current); horizontalAlignment: Text.AlignRight }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            }
            ListView {
                id: profileList
                objectName: "profileList"
                x: 1; y: tableHeader.visible ? 39 : 1
                width: parent.width - 2; height: parent.height - y - 1
                EmptyState { anchors.centerIn: parent; width: Math.min(420, parent.width); visible: profileList.count === 0 && !profilesBridge.loading; title: search.text ? qsTr("No matching profiles") : qsTr("Your first profile starts here"); description: search.text ? qsTr("Try a different name, tag or proxy.") : qsTr("Create a browser profile or import existing accounts."); icon: "user"
                    PrimaryButton { objectName: "emptyCreate"; visible: !search.text && profilesBridge.canManage; text: qsTr("Create a profile"); icon: "plus"; enabled: !profilesBridge.busy; onClicked: profilesBridge.createProfile(root.engines[newProfileEngine.currentIndex]) }
                    PrimaryButton { objectName: "emptyMove"; visible: !search.text && profilesBridge.canManage; secondary: true; text: qsTr("Move from another browser"); icon: "folder"; enabled: !profilesBridge.busy; onClicked: moveInDialog.openNew() }
                }
                BusyIndicator { anchors.centerIn: parent; running: profilesBridge.loading && profileList.count === 0; visible: running }
                model: profilesBridge.model
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: ProfileRow {
                    id: profileRow
                    width: ListView.view.width
                    last: index === profileList.count - 1
                    chosen: root.chosen.indexOf(model.name) >= 0
                    onSelectionToggled: function(selected) { operationsBridge.selectProfile(model.name, selected) }
                    name: model.name
                    note: model.note
                    label: model.label
                    labelTone: model.labelTone
                    ident: model.id
                    browser: model.browser
                    proxy: model.proxy
                    exitAddress: model.exit
                    exitShared: model.exitShared
                    health: model.health
                    healthTooltip: model.healthTooltip
                    lastActive: model.lastActive
                    status: model.status
                    tags: model.tags
                    running: model.running
                    lockedBy: model.lockedBy
                    lockExpires: model.lockExpires
                    canRun: profilesBridge.canRun
                    startAllowed: model.startAllowed
                    stopAllowed: model.stopAllowed
                    canManage: model.editAllowed
                    canAdmin: model.deleteAllowed
                    onStartClicked: profilesBridge.startProfile(model.name)
                    onStopClicked: profilesBridge.stopProfile(model.name)
                    onSettingsClicked: root.openProfileModal(model.name)
                    onDeleteClicked: root.confirmDelete(model.name)
                    onContextRequested: function(x, y) {
                        root.contextProfile = model.name
                        root.contextActions = profilesBridge.actionState(model.name)
                        var point = profileRow.mapToItem(root, x, y)
                        profileMenu.popup(point.x, point.y)
                    }
                }
            }
        }
    }
    WorkspaceDialog {
        id: batchDialog
        objectName: "batchDialog"
        modal: true
        width: Math.min(600, root.width - 80)
        height: Math.min(batchForm.implicitHeight + 44, root.height - 40)
        anchors.centerIn: Overlay.overlay
        padding: 0
        property int source: 0
        property string error: ""
        readonly property var sources: ["none", "list", "pool"]
        readonly property int pasted: batchProxies.text.split("\n").filter(function(line) { return line.trim() !== "" }).length
        readonly property int total: source === 1 ? pasted : parseInt(batchCount.text) || 0
        property string like: ""
        function openNew() { error = ""; like = ""; batchEngine.currentIndex = Math.max(0, root.engines.indexOf(browserSettingsBridge.engine)); open() }
        function openLike(name) {
            var form = profilesBridge.copyForm(name)
            error = ""; like = name; source = 0
            batchName.text = form.name; batchTag.text = form.tag; batchCount.text = "1"
            batchEngine.currentIndex = Math.max(0, root.engines.indexOf(form.engine))
            open()
        }
        Connections {
            target: profilesBridge
            function onProfilesCreated(problem) {
                batchDialog.error = problem
                if (problem === "") { batchDialog.close(); batchProxies.text = "" }
            }
        }
        background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: ColumnLayout {
            id: batchForm
            anchors.fill: parent; anchors.margins: 22; spacing: 14
            Text { objectName: "batchTitle"; Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText; text: batchDialog.like ? qsTr("Copy of ") + batchDialog.like : qsTr("Create several profiles"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { visible: batchDialog.like !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: qsTr("Browser settings, start pages and extensions are copied. Cookies, passwords, 2FA, proxy and fingerprint are not: with them sites would link the accounts.") }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                FormField { id: batchName; objectName: "batchName"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Name"); placeholder: qsTr("Profile 01, Profile 02...") }
                FormField { id: batchTag; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Tag"); placeholder: qsTr("Optional") }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 7
                    Text { text: qsTr("Browser"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { id: batchEngine; enabled: batchDialog.like === ""; Layout.fillWidth: true; Layout.preferredHeight: 40; model: ["Glint", "Camoufox", "CloakBrowser"]; notes: root.engineNotes; Accessible.name: qsTr("Browser") }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 7
                    Text { text: qsTr("Proxies"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { objectName: "batchSource"; Layout.fillWidth: true; Layout.preferredHeight: 40; model: ["Without proxies", "Paste a list, one per profile", "Free proxies of a group"]; currentIndex: batchDialog.source; onActivated: function(index) { batchDialog.source = index; batchDialog.error = "" } Accessible.name: qsTr("Proxies") }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                visible: batchDialog.source !== 1
                FormField { id: batchCount; objectName: "batchCount"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("How many"); text: "10" }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.minimumWidth: 180; Layout.preferredWidth: 1; spacing: 7
                    opacity: batchDialog.source === 2 ? 1 : 0; enabled: batchDialog.source === 2
                    Text { text: qsTr("Proxy group"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { id: batchPool; Layout.fillWidth: true; Layout.preferredHeight: 40; model: proxiesBridge.poolsModel; textRole: "name"; displayText: currentText === "All pools" ? qsTr("Choose a group") : currentText; Accessible.name: qsTr("Proxy group") }
                }
            }
            Rectangle {
                visible: batchDialog.source === 1
                Layout.fillWidth: true; Layout.preferredHeight: 170; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                ScrollView {
                    anchors.fill: parent; anchors.margins: 10; clip: true
                    TextArea { id: batchProxies; objectName: "batchProxies"; color: Theme.text; placeholderText: "203.0.113.10:1080:user:password\n203.0.113.11:1080:user:password"; placeholderTextColor: Theme.dim; background: Item {} font.family: Theme.monoFamily; font.pixelSize: 12; onTextChanged: batchDialog.error = "" }
                }
            }
            Text { objectName: "batchError"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: language.shown(batchDialog.error, language.current); textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12 }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Item { Layout.fillWidth: true }
                PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: batchDialog.close() }
                PrimaryButton {
                    objectName: "batchCreate"
                    text: batchDialog.total > 0 ? qsTr("Create ") + batchDialog.total : qsTr("Create")
                    icon: "plus"
                    enabled: importButtonState.allowed
                    onClicked: profilesBridge.createProfiles(JSON.stringify({
                        like: batchDialog.like, name: batchName.text.trim() || qsTr("Profile"), tag: batchTag.text, count: batchCount.text, engine: root.engines[batchEngine.currentIndex],
                        source: batchDialog.sources[batchDialog.source], proxies: batchProxies.text, pool: batchPool.currentText === "All pools" ? "" : batchPool.currentText
                    }))
                }
            }
        }
    }
    WorkspaceDialog {
        id: importDialog
        objectName: "importDialog"
        modal: true
        width: Math.min(640, root.width - 80)
        height: Math.min(importForm.implicitHeight + 44, root.height - 40)
        anchors.centerIn: Overlay.overlay
        padding: 0
        property bool own: false  // the person writes the order
        property var found: ({template: "", columns: [], count: 0, wrong: [], proxies: 0, lost: 0, shared: 0, signins: 0, dead: 0})
        readonly property var words: ({email: qsTr("e-mail"), name: qsTr("login"), password: qsTr("password"), secret_key: qsTr("2FA key"), twofa_url: qsTr("link to 2FA codes")})
        readonly property string order: found.columns.map(function(name) { return words[name] || qsTr("other data") }).join(", ")
        readonly property int fits: found.count - (own ? 0 : found.wrong.length)
        onOpened: { own = false; found = profilesBridge.readAccounts(importLines.text) }
        background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: ColumnLayout {
            id: importForm
            anchors.fill: parent; anchors.margins: 22; spacing: 14
            Text { Layout.fillWidth: true; text: qsTr("Import account list"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: qsTr("Paste the accounts as you received them, one per line. Each becomes a profile, and its login and password are kept in the variables of that profile. You sign in to the site yourself or with a scenario.") }
            Text { objectName: "importTeamNote"; visible: appState.cloudEnabled; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12; text: qsTr("You are working in a team: logins, passwords and 2FA keys are kept on the server of the team. Members who may open these profiles can see them.") }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 190; Layout.minimumHeight: 80; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                ScrollView {
                    anchors.fill: parent; anchors.margins: 10; clip: true
                    TextArea { id: importLines; objectName: "importLines"; color: Theme.text; placeholderText: "anna@example.com:password\nboris@example.com:password"; placeholderTextColor: Theme.dim; background: Item {} font.family: Theme.monoFamily; font.pixelSize: 12; onTextChanged: importDialog.found = profilesBridge.readAccounts(text) }
                }
            }
            Text {
                objectName: "importFound"
                Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 12
                visible: importDialog.found.count > 0 && !importDialog.own
                readonly property bool good: importDialog.found.template !== ""
                color: good && !importDialog.found.wrong.length ? Theme.success : Theme.warning
                text: !good ? qsTr("The order of the data was not recognized. Write it yourself.")
                    : qsTr("Recognized: ") + importDialog.order + "." + (importDialog.found.wrong.length ? " " + qsTr("These lines look different: ") + importDialog.found.wrong.slice(0, 5).join(", ") + (importDialog.found.wrong.length > 5 ? "..." : "") : "")
            }
            Text {
                objectName: "importProxies"
                Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 12
                readonly property int missing: importDialog.found.count - importDialog.found.proxies
                visible: !importDialog.own && importDialog.found.template !== "" && (importDialog.found.proxies > 0 || importDialog.found.lost > 0)
                color: importDialog.found.lost > 0 || importDialog.found.shared > 0 || (missing > 0 && importProxyPool.currentText === "All pools") ? Theme.warning : Theme.success
                text: importDialog.found.lost > 0 ? qsTr("There is a proxy in these lines, but not at the end, and the profiles will be created without it. Move it to the end of the line.")
                    : qsTr("Profiles that get a proxy from their own line: ") + importDialog.found.proxies + "." + (missing > 0 && importProxyPool.currentText === "All pools" ? " " + qsTr("Without a proxy: ") + missing + "." : "")
                        + (importDialog.found.shared > 0 ? " " + qsTr("Profiles with the same proxy: ") + importDialog.found.shared + ". " + qsTr("Sites can connect their accounts.") : "")
            }
            Text {
                objectName: "importSignins"
                Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 12
                visible: !importDialog.own && importDialog.found.template !== "" && importDialog.found.signins + importDialog.found.dead > 0
                color: importDialog.found.dead > 0 ? Theme.warning : Theme.success
                text: (importDialog.found.signins > 0 ? qsTr("Profiles that get cookies with a sign-in: ") + importDialog.found.signins + ". " : "") + (importDialog.found.dead > 0 ? qsTr("Cookies are expired or broken, these profiles will be created without them: ") + importDialog.found.dead + "." : "")
            }
            FormField { id: importTemplate; objectName: "importTemplate"; Layout.fillWidth: true; visible: importDialog.own; label: qsTr("Order of the data in a line"); placeholder: "{email}:{password}" }
            Text { Layout.fillWidth: true; visible: importDialog.own; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("Names in braces, with the same divider as in your lines: {name}, {email}, {password}, {secret_key} for 2FA. Any other name becomes a variable.") }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                FormField { id: importTag; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Tag"); placeholder: qsTr("Optional") }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.minimumWidth: 180; Layout.preferredWidth: 1; spacing: 7
                    Text { text: !importDialog.own && importDialog.found.proxies > 0 ? qsTr("Proxies for the other lines") : qsTr("Proxies"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { id: importProxyPool; objectName: "importProxyPool"; Layout.fillWidth: true; Layout.preferredHeight: 40; model: proxiesBridge.poolsModel; textRole: "name"; displayText: currentText === "All pools" ? qsTr("Without proxies") : qsTr("From the group ") + (currentText === "Default" ? qsTr("Default") : currentText); Accessible.name: qsTr("Proxies") }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                PrimaryButton { objectName: "importOwnOrder"; secondary: true; text: importDialog.own ? qsTr("Recognize by itself") : qsTr("Write the order"); onClicked: { if (!importDialog.own && importTemplate.text === "") importTemplate.text = importDialog.found.template; importDialog.own = !importDialog.own } }
                Item { Layout.fillWidth: true }
                PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: importDialog.close() }
                PrimaryButton {
                    objectName: "importSubmit"
                    text: importDialog.fits > 0 ? qsTr("Create ") + importDialog.fits : qsTr("Create")
                    icon: "plus"
                    enabled: profilesBridge.canManage && !profilesBridge.busy && importDialog.found.count > 0 && (importDialog.own ? importTemplate.text.trim() !== "" : importDialog.found.template !== "")
                    onClicked: profilesBridge.importProfiles(importLines.text, importDialog.own ? importTemplate.text : importDialog.found.template, importTag.text, importProxyPool.currentText === "All pools" ? "" : importProxyPool.currentText)
                }
            }
        }
    }

    WorkspaceDialog {
        id: tagsDialog
        objectName: "tagsDialog"
        modal: true
        width: Math.min(480, root.width - 80)
        height: 520
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            spacing: 14
            padding: 22
            RowLayout {
                width: parent.width - 44
                Text { text: qsTr("Profile Tags"); color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 40; text: ""; icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: tagCreateDialog.open() }
            }
            Text { width: parent.width - 44; text: qsTr("Create tags here, then assign them in profile settings."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
            ListView {
                width: parent.width - 44
                height: 360
                model: settingsBridge.stagesModel
                spacing: 8
                clip: true
                delegate: Rectangle {
                    width: ListView.view.width
                    height: 42
                    radius: 11
                    color: Theme.subtle
                    border.color: Theme.border
                    Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: model.name; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    PrimaryButton { anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter; width: 34; height: 28; text: ""; icon: "trash"; danger: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: { settingsBridge.deleteStage(model.name); profilesBridge.refresh() } }
                }
            }
        }
    }

    WorkspaceDialog {
        id: tagCreateDialog
        objectName: "tagCreateDialog"
        modal: true
        width: Math.min(420, root.width - 100)
        height: 210
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            spacing: 14
            padding: 22
            Text { text: qsTr("New Tag"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: tagName; width: parent.width - 44; label: qsTr("Tag name") }
            Row {
                spacing: 10
                PrimaryButton { width: 110; text: qsTr("Create"); icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: { settingsBridge.addStage(tagName.text); profilesBridge.refresh(); tagCreateDialog.close() } }
                PrimaryButton { width: 100; text: qsTr("Cancel"); secondary: true; onClicked: tagCreateDialog.close() }
            }
        }
    }

    component SectionTitle: Text { color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
    component Hint: Text { color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
    component CodeEditor: Rectangle {
        radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
    }
    WorkspaceDialog {
        id: profileDialog
        objectName: "profileDialog"
        modal: true
        width: Math.min(880, root.width - 80)
        height: Math.min(620, root.height - 60)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: RowLayout {
            spacing: 0
            Rectangle {
                Layout.preferredWidth: 196; Layout.fillHeight: true
                radius: Theme.radiusLg; color: Theme.input
                Column {
                    x: 12; y: 22; width: parent.width - 24; spacing: 4
                    Text { x: 8; width: parent.width - 16; text: root.editingProfile; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Text { x: 8; bottomPadding: 14; text: root.engineLabel; color: Theme.muted; font.pixelSize: 12 }
                    ProfileTab { title: qsTr("General"); tabId: "profile" }
                    ProfileTab { title: qsTr("Fingerprint"); tabId: "fingerprint" }
                    ProfileTab { title: qsTr("Cookies"); tabId: "cookies"; visible: profilesBridge.canEditCookies }
                    ProfileTab { title: qsTr("Extensions"); tabId: "extensions" }
                        ProfileTab { title: qsTr("Variables"); tabId: "variables" }
                    ProfileTab { title: qsTr("Advanced"); tabId: "browser" }
                }
            }
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
                Flickable {
                    id: profileFlick
                    Layout.fillWidth: true; Layout.fillHeight: true
                    contentWidth: width; contentHeight: modalContent.implicitHeight + 44; clip: true
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    ColumnLayout {
                        id: modalContent
                        x: 24; y: 22; width: parent.width - 48; spacing: 0
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 16
                            visible: root.profileSettingsTab === "profile"
                            SectionTitle { text: qsTr("General") }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editName; objectName: "profileName"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Name") }
                                FormField { id: editStage; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Tag"); placeholder: qsTr("For example: shop") }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 7
                                visible: !appState.cloudEnabled || root.teamNotes
                                Text { visible: root.teamNotes; text: qsTr("State"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                                PlainComboBox { id: editLabel; objectName: "profileState"; visible: root.teamNotes; Layout.fillWidth: true; model: ["No state", "New", "Warming up", "Ready", "Needs a check", "Blocked"]; Accessible.name: qsTr("State") }
                                Text { text: root.teamNotes ? qsTr("Note for the team") : qsTr("Note"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                                CodeEditor {
                                    Layout.fillWidth: true; Layout.preferredHeight: 74
                                    ScrollView {
                                        anchors.fill: parent; anchors.margins: 4; clip: true
                                        TextArea { id: editNote; objectName: "profileNote"; color: Theme.text; placeholderText: root.teamNotes ? qsTr("Everyone with access to the profile sees it. No passwords here.") : qsTr("Anything to remember. Shown in the list, stays on this computer."); placeholderTextColor: Theme.dim; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; font.pixelSize: 13; background: Item {} Accessible.name: qsTr("Note") }
                                    }
                                }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 7
                                Text { text: qsTr("Start pages"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                                CodeEditor {
                                    Layout.fillWidth: true; Layout.preferredHeight: 74
                                    ScrollView {
                                        anchors.fill: parent; anchors.margins: 4; clip: true
                                        TextArea { id: editStartPages; objectName: "profileStartPages"; color: Theme.text; placeholderText: qsTr("Sites that open with the profile, one in a line. Empty: those from Settings."); placeholderTextColor: Theme.dim; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; font.pixelSize: 13; background: Item {} }
                                    }
                                }
                            }
                            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                            SectionTitle { text: qsTr("Proxy") }
                            PlainComboBox { id: editProxyChoice; objectName: "profileProxyChoice"; Layout.fillWidth: true; model: root.proxyChoices; textRole: "label"; onActivated: root.proxyReport = ({}) }
                            FormField {
                                id: editProxy; objectName: "profileProxy"; Layout.fillWidth: true
                                visible: editProxyChoice.currentIndex <= 0
                                label: qsTr("Address"); placeholder: qsTr("host:port:user:password or socks5://user:password@host:port")
                                onTextChanged: root.proxyReport = ({})
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 12
                                PrimaryButton {
                                    objectName: "checkProfileProxy"
                                    text: root.proxyReport.pending ? qsTr("Checking...") : qsTr("Check proxy"); secondary: true
                                    enabled: !root.proxyReport.pending && root.proxyText() !== ""
                                    onClicked: { root.proxyReport = ({ pending: true }); profilesBridge.checkProxy(root.proxyText()) }
                                }
                                Text {
                                    objectName: "profileProxyResult"
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 13
                                    text: root.proxyReport.message ? language.shown(root.proxyReport.message, language.current).replace(root.proxyReport.country || "\u0000", language.place(root.proxyReport.country, language.current)).replace(/ ms$/, qsTr(" ms")) + (root.proxyReport.network === "hosting" ? "\n" + qsTr("Sites can see that this is the address of a data center. Social networks and advertising often trust it less than a home one.") : root.proxyReport.network === "isp" ? "\n" + qsTr("Sites see the address of an ordinary internet provider.") : "") : (root.proxyText() === "" ? qsTr("Without a proxy, sites see your own address.") : "")
                                    color: root.proxyReport.ok === true ? Theme.success : root.proxyReport.ok === false ? Theme.danger : Theme.muted
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 16
                            visible: root.profileSettingsTab === "fingerprint"
                            SectionTitle { text: qsTr("Fingerprint") }
                            Hint { Layout.fillWidth: true; text: qsTr("Leave fields empty for a consistent automatic fingerprint: language and timezone follow the proxy's country, hardware stays the same for this profile. Change a value only when a site requires it.") }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editLocale; objectName: "profileLocale"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Language"); placeholder: qsTr("Automatic, or pl-PL") }
                                FormField { id: editTimezone; objectName: "profileTimezone"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Timezone"); placeholder: qsTr("Automatic, or Europe/Warsaw") }
                            }
                            SectionTitle { visible: root.editingEngine === "native"; text: qsTr("The computer that sites see") }
                            Rectangle {
                                objectName: "glintDevice"; visible: root.editingEngine === "native" && root.glintDevice.threads !== undefined
                                Layout.fillWidth: true; implicitHeight: deviceGrid.implicitHeight + 28; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                                GridLayout {
                                    id: deviceGrid
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 14; columns: 2; columnSpacing: 20; rowSpacing: 8
                                    Repeater {
                                        model: [qsTr("Graphics card"), root.glintDevice.card || (root.glintDevice.threads === undefined ? "" : qsTr("None, the processor draws")), qsTr("Processor threads"), root.glintDevice.threads || "", qsTr("Memory"), root.glintDevice.memory ? root.glintDevice.memory + qsTr(" GB") : "", qsTr("Screen"), root.glintDevice.screen || ""]
                                        delegate: Text { required property string modelData; required property int index; Layout.fillWidth: index % 2 === 1; textFormat: Text.PlainText; text: modelData; color: index % 2 ? Theme.text : Theme.muted; font.pixelSize: 13; font.weight: index % 2 ? Font.DemiBold : Font.Normal; elide: Text.ElideRight }
                                    }
                                }
                            }
                            Hint { objectName: "glintDeviceLater"; visible: root.editingEngine === "native" && root.glintDevice.threads === undefined; Layout.fillWidth: true; text: qsTr("It is chosen when the profile opens for the first time, and you will see it here.") }
                            Hint { visible: root.editingEngine === "native"; Layout.fillWidth: true; text: qsTr("It was chosen once and does not change, so that sites recognize the same computer. The text of pages is drawn in its own way, too. The variants suit this computer, so two profiles can have the same processor and memory.") }
                            PrimaryButton {
                                objectName: "anotherDevice"; visible: root.editingEngine === "native" && root.glintDevice.threads !== undefined; text: qsTr("Choose another computer"); icon: "refresh"; secondary: true
                                onClicked: deviceConfirm.ask(qsTr("Sites will see another computer in this profile. If you are signed in somewhere, the site may ask you to confirm the sign-in or think that somebody else has come. It is better for a new account: clear the cookies as well."), function() { if (profilesBridge.chooseAnotherDevice(root.editingProfile)) root.glintDevice = profilesBridge.glintDevice(root.editingProfile) }, qsTr("Choose another"))
                            }
                            RowLayout {
                                visible: root.editingEngine !== "native"
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editWebgl; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Graphics vendor"); placeholder: qsTr("Automatic") }
                                FormField { id: editCpu; objectName: "profileCpu"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: qsTr("Processor cores"); placeholder: qsTr("Automatic, or 8") }
                            }
                            FormField { id: editUserAgent; visible: root.editingEngine !== "native"; Layout.fillWidth: true; label: qsTr("User agent"); placeholder: qsTr("Automatic (recommended: must match the browser version)") }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "cookies" && profilesBridge.canEditCookies
                            SectionTitle { text: qsTr("Cookies") }
                            Hint { Layout.fillWidth: true; text: qsTr("Paste an export to replace every cookie of this profile: JSON from another browser or an extension such as EditThisCookie or Cookie-Editor, or a cookies.txt file. The browser starts briefly to apply it. Encrypted values shown here cannot be reused.") }
                            CodeEditor { Layout.fillWidth: true; Layout.preferredHeight: 380
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileCookiesJson; objectName: "cookieEditor"; enabled: !root.cookiesLoading; placeholderText: root.cookiesLoading ? qsTr("Loading cookies...") : ""; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} } }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "extensions"
                            SectionTitle { text: qsTr("Extensions") }
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length === 0; text: qsTr("No extensions for ") + root.engineLabel + qsTr(" yet. Add them on the Extensions page.") }
                            PlainCheckBox {
                                objectName: "ownExtensions"
                                visible: root.extensionRows.length > 0
                                text: qsTr("Choose extensions for this profile")
                                checked: root.ownExtensions
                                onToggled: root.ownExtensions = checked
                            }
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length > 0; text: root.ownExtensions ? qsTr("Only the extensions marked here are loaded, whatever the Extensions page says. New ones are not added by themselves.") : qsTr("This profile loads the extensions switched on at the Extensions page.") }
                            Repeater {
                                model: root.extensionRows
                                delegate: PlainCheckBox {
                                    required property var modelData
                                    objectName: "profileExtension"
                                    Layout.fillWidth: true
                                    enabled: root.ownExtensions
                                    text: modelData.name
                                    checked: modelData.used
                                    onToggled: root.useExtension(modelData.id, checked)
                                }
                            }
                            Text { objectName: "keptOut"; Layout.fillWidth: true; visible: root.keptOut !== ""; textFormat: Text.PlainText; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12; text: qsTr("Not loaded here, because it can change the proxy of this profile: ") + root.keptOut }
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length > 0; text: qsTr("Changes apply the next time this profile opens.") }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "variables"
                            SectionTitle { text: qsTr("Variables") }
                            Text { objectName: "variablesTeamNote"; visible: appState.cloudEnabled; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12; text: qsTr("You are working in a team: logins, passwords and 2FA keys are kept on the server of the team. Members who may open these profiles can see them.") }
                            FormField {
                                id: twoFactorSecret; objectName: "twoFactorSecret"; Layout.fillWidth: true
                                property var found: ({ state: "empty" })
                                label: qsTr("Two-factor secret (2FA)"); placeholder: qsTr("JBSW Y3DP EHPK 3PXP")
                                onTextChanged: found = twoFactorBridge.look(text)
                                onEditingFinished: if (found.state !== "wrong") profileVarsJson.text = twoFactorBridge.withSecret(profileVarsJson.text, text)
                                Timer { interval: 1000; repeat: true; running: twoFactorSecret.visible && twoFactorSecret.found.state === "ok"; onTriggered: twoFactorSecret.found = twoFactorBridge.look(twoFactorSecret.text) }
                            }
                            Text {
                                objectName: "twoFactorCode"; Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                                text: twoFactorSecret.found.state === "ok" ? qsTr("Code now: ") + twoFactorSecret.found.code + qsTr(", changes in ") + twoFactorSecret.found.seconds + qsTr(" s") : twoFactorSecret.found.state === "wrong" ? qsTr("This is not a two-factor secret") : qsTr("The letters that a site shows next to the QR code. The code is then in the menu of the profile and in scenarios as {{2fa_code}}.")
                                color: twoFactorSecret.found.state === "ok" ? Theme.success : twoFactorSecret.found.state === "wrong" ? Theme.danger : Theme.muted
                            }
                            Hint { Layout.fillWidth: true; text: qsTr("Values of this profile for scenarios: a login, a password, a city. In a step write the name in double braces: {{password}}.") }
                            VariableRows { objectName: "variableRows"; Layout.fillWidth: true; visible: !variablesAsText.on; json: profileVarsJson.text; secret: twoFactorSecret.text; onEdited: function(json) { profileVarsJson.text = json } }
                            PrimaryButton {
                                id: variablesAsText; objectName: "variablesAsText"
                                property bool on: false
                                secondary: true; text: on ? qsTr("Show as a table") : qsTr("Show as text (JSON)"); onClicked: on = !on
                            }
                            CodeEditor { visible: variablesAsText.on; Layout.fillWidth: true; Layout.preferredHeight: 300
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileVarsJson; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} } }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "browser"
                            RowLayout {
                                Layout.fillWidth: true
                                SectionTitle { Layout.fillWidth: true; text: qsTr("Advanced") }
                                PrimaryButton {
                                    objectName: "nativePinEnvironment"
                                    visible: root.editingEngine === "native"
                                    text: qsTr("Pin environment"); secondary: true
                                    enabled: profilesBridge.canManage && !profilesBridge.busy
                                    tooltip: qsTr("Copy requested viewport, locale, media and privacy values into this draft. Permissions, binaries and headers are not copied. Save to apply.")
                                    onClicked: {
                                        var prepared = profilesBridge.pinNativeProfileDefaultsJson(profileBrowserSettingsJson.text)
                                        if (prepared !== "") profileBrowserSettingsJson.text = prepared
                                    }
                                }
                            }
                            Hint { Layout.fillWidth: true; text: qsTr("Every ") + root.engineLabel + qsTr(" setting of this profile as JSON. Settings that are not listed follow the Browser engines page.") }
                            CodeEditor { Layout.fillWidth: true; Layout.preferredHeight: 370
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileBrowserSettingsJson; objectName: "profileBrowserSettingsEditor"; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} wrapMode: TextArea.Wrap } }
                            }
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                RowLayout {
                    Layout.fillWidth: true; Layout.margins: 14; Layout.leftMargin: 24; spacing: 8
                    Text { objectName: "profileFormError"; Layout.fillWidth: true; text: language.shown(root.formError, language.current); textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12; wrapMode: Text.WordWrap }
                    PrimaryButton { visible: root.profileSettingsTab === "cookies"; text: qsTr("Reload"); secondary: true; enabled: !root.cookiesLoading; onClicked: { root.cookiesLoading = true; profilesBridge.loadCookies(root.editingProfile) } }
                    PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: profileDialog.close() }
                    PrimaryButton {
                        objectName: root.profileSettingsTab === "browser" ? "profileBrowserSettingsSave" : root.profileSettingsTab === "cookies" ? "cookieSave" : "profileSave"
                        text: root.profileSettingsTab === "cookies" ? qsTr("Replace cookies") : qsTr("Save")
                        enabled: profilesBridge.canManage && !profilesBridge.busy && !(root.profileSettingsTab === "cookies" && root.cookiesLoading)
                        onClicked: root.saveSection()
                    }
                }
            }
        }
    }

    WorkspaceDialog {
        id: variablesDialog
        objectName: "variablesDialog"
        modal: true
        width: Math.min(860, root.width - 80)
        height: Math.min(560, root.height - 80)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 16
            RowLayout {
                width: parent.width
                height: 38
                Text { text: qsTr("Variables on this computer"); color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 104; text: qsTr("Close"); secondary: true; onClicked: variablesDialog.close() }
            }
            Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: qsTr("Values that all scenarios can use, for example the text of one message for every profile. In a step write the name in double braces: {{message}}.") }
            RowLayout {
                width: parent.width
                height: parent.height - y
                spacing: 16
                ListView {
                    id: variablesList
                    Text { anchors.centerIn: parent; width: parent.width - 40; visible: variablesList.count === 0; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 12; text: qsTr("Nothing here yet. Write a name and a value on the right and press Save.") }
                    Layout.preferredWidth: 330
                    Layout.fillHeight: true
                    model: settingsBridge.variablesModel
                    spacing: 8
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: 54
                        radius: 12
                        color: Theme.subtle
                        border.color: Theme.border
                        Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 24; textFormat: Text.PlainText; text: model.key + ": " + model.value; color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                        MouseArea { anchors.fill: parent; onClicked: { sharedKey.text = model.key; sharedType.text = model.type; sharedValue.text = settingsBridge.getVariable(model.key).value || "" } }
                    }
                }
                Column {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14
                    FormField { id: sharedKey; width: parent.width; label: qsTr("Name"); placeholder: "message" }
                    Row {
                        width: parent.width
                        spacing: 10
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("Text"); secondary: sharedType.text !== "string"; onClicked: sharedType.text = "string" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("Number"); secondary: sharedType.text !== "number"; onClicked: sharedType.text = "number" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("List"); secondary: sharedType.text !== "list"; onClicked: sharedType.text = "list" }
                    }
                    FormField { id: sharedType; visible: false; text: "string" }
                    Text { text: qsTr("Value"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                    Rectangle { width: parent.width; height: Math.max(80, Math.min(190, variablesDialog.height - 370)); radius: Theme.radiusSm; color: Theme.subtle; border.color: Theme.border
                        TextArea { id: sharedValue; anchors.fill: parent; anchors.margins: 10; color: Theme.text; placeholderText: qsTr("Value or one list item per line"); placeholderTextColor: Theme.dim; background: Item {} wrapMode: TextArea.Wrap; font.pixelSize: 13 }
                    }
                    Row {
                        spacing: 10
                        PrimaryButton { width: 130; text: qsTr("Save"); icon: "save"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: settingsBridge.saveVariable(sharedKey.text, sharedType.text, sharedValue.text) }
                        PrimaryButton { width: 110; text: qsTr("Delete"); danger: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: settingsBridge.deleteVariable(sharedKey.text) }
                    }
                }
            }
        }
    }

    PlainMenu {
        id: profileMenu
        PlainMenuItem { text: qsTr("Open browser"); enabled: !!root.contextActions.startAllowed; onTriggered: profilesBridge.startProfile(root.contextProfile) }
        PlainMenuItem { text: qsTr("Stop browser"); visible: !!root.contextActions.stopAllowed; onTriggered: profilesBridge.stopProfile(root.contextProfile) }
        PlainMenuItem { objectName: "twoFactorItem"; visible: root.contextProfile !== "" && twoFactorBridge.hasSecret(root.contextProfile); text: qsTr("Copy 2FA code"); onTriggered: twoFactorBridge.copyCode(root.contextProfile) }
        PlainMenuItem { objectName: "changeIpItem"; readonly property string proxy: ipChangeBridge.revision >= 0 && root.contextProfile ? ipChangeBridge.proxyOf(root.contextProfile) : ""; visible: proxy !== ""; text: qsTr("Change IP"); enabled: profilesBridge.canRun && !ipChangeBridge.isRunning(proxy); onTriggered: ipChangeBridge.change(proxy) }
        PlainMenuItem { objectName: "downloadsItem"; text: qsTr("Downloaded files"); onTriggered: profilesBridge.openDownloads(root.contextProfile) }
        PlainMenuItem { text: qsTr("Run scenario..."); enabled: !!root.contextActions.startAllowed; onTriggered: operationsBridge.prepareRun(root.contextProfile) }
        PlainMenuSeparator {}
        PlainMenuItem { text: qsTr("Profile settings"); enabled: !!root.contextActions.editAllowed; onTriggered: root.openProfileModal(root.contextProfile) }
        PlainMenuItem { objectName: "historyItem"; text: qsTr("History"); onTriggered: historyDialog.openFor(root.contextProfile) }
        PlainMenuItem { objectName: "copyProfileItem"; text: qsTr("Copy profile"); enabled: importButtonState.allowed; onTriggered: batchDialog.openLike(root.contextProfile) }
        PlainMenuItem { objectName: "browserMoveItem"; readonly property string target: root.contextActions && root.contextProfile ? profilesBridge.browserMove(root.contextProfile) : ""; visible: target !== ""; text: target === "native" ? qsTr("Move to Glint") : qsTr("Go back to the previous browser"); enabled: !!root.contextActions.editAllowed && !profilesBridge.busy; onTriggered: root.confirmBrowser([root.contextProfile], target) }
        PlainMenuItem { text: qsTr("Profile health check"); enabled: !!root.contextActions.startAllowed; onTriggered: profilesBridge.runHealthCheck(root.contextProfile) }
        PlainMenuItem {
            text: qsTr("Unlock profile")
            visible: root.contextActions.status === "Locked"
            enabled: !!root.contextActions.unlockAllowed
            onTriggered: {
                var name = root.contextProfile
                confirmDialog.ask(qsTr('Unlock "') + name + qsTr('"? Confirm its browser has stopped on all devices.'),
                                  function() { profilesBridge.forceUnlockProfile(name) }, qsTr("Unlock"))
            }
        }
        PlainMenuSeparator {}
        PlainMenuItem { danger: true; text: qsTr("Delete profile"); enabled: !!root.contextActions.deleteAllowed; onTriggered: root.confirmDelete(root.contextProfile) }
    }
}
