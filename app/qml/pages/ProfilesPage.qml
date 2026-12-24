import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

Item {
    id: root
    clip: true
    property string editingId: ""
    property string editingEngine: "camoufox"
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
        function onProfileSaved(name) { if (name === root.editingProfile) profileDialog.close() }
        function onProfilesImportFinished(remaining) {
            if (remaining) importLines.text = remaining
            else importDialog.close()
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
        if (!data.name) { appState.notify("Profile is unavailable; refresh the list"); return }
        editingEngine = data.engine
        editingId = data.id || ""
        editingProfile = profileName
        editName.text = data.name || profileName
        editStage.text = data.stage || ""
        editNote.text = data.note || ""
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
        if (tab === "variables") profileVarsJson.text = profilesBridge.getProfileVariables(editingProfile)
        if (tab === "cookies") { profileCookiesJson.text = ""; cookiesLoading = true; profilesBridge.loadCookies(editingProfile) }
        if (tab === "browser") profileBrowserSettingsJson.text = profilesBridge.getProfileBrowserSettingsJson(editingProfile, root.editingEngine)
    }
    function openVariablesModal(profileName) {
        openProfileTab(profileName, "variables")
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
        property string title: "Tab"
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
    function useExtension(id, used) {
        extensionRows = extensionRows.map(function(row) { return row.id === id ? {id: row.id, name: row.name, used: used} : row })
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
            locale: editLocale.text, timezone: editTimezone.text, user_agent: editUserAgent.text,
            webgl_vendor: editWebgl.text, hardware_concurrency: editCpu.text,
            extension_choice: ownExtensions ? extensionRows.filter(function(row) { return row.used }).map(function(row) { return row.id }) : null
        })
        formError = profilesBridge.profileFormError(form)
        if (formError === "") profilesBridge.saveProfileForm(editingProfile, form)
    }

    Component.onCompleted: profilesBridge.setSearch("")
    function confirmDeleteMany(names) {
        confirmDialog.ask("Delete " + (names.length === 1 ? "1 profile" : names.length + " profiles") + "? They can be restored with their cookies for 30 days: More ways to add, Deleted profiles.", function() { profilesBridge.deleteProfiles(names); operationsBridge.clearSelection() })
    }
    function confirmDelete(name) {
        confirmDialog.ask('Delete profile "' + name + '"? ' + (appState.cloudEnabled ? "This action cannot be undone." : "It can be restored with its cookies for 30 days: More ways to add, Deleted profiles."), function() { profilesBridge.deleteProfile(name) })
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
        if (clearAll) confirmDialog.ask('Clear ALL cookies for local profile "' + target + '"?',
            function() { profilesBridge.saveProfileCookiesJson(target, draft) }, "Clear cookies")
        else profilesBridge.saveProfileCookiesJson(target, draft)
    }
    ConfirmDialog { id: confirmDialog }
    Menu {
        id: selectedActionsMenu
        parent: selectedActionsButton; y: selectedActionsButton.height
        MenuItem { text: "Schedule scenario"; enabled: scenariosBridge.canRun; onTriggered: appState.setPage("ScenarioRuns") }
        MenuItem { text: appState.cloudEnabled ? "Bulk edit / export (local only)" : "Bulk edit / export"; enabled: !appState.cloudEnabled; onTriggered: { profileActions.mode = "bulk"; profileActionsDialog.open() } }
        MenuItem { text: appState.cloudEnabled ? "Profile archive (local only)" : "Full profile archive"; enabled: !appState.cloudEnabled; onTriggered: { profileActions.mode = "backup"; profileActionsDialog.open() } }
    }
    WorkspaceDialog {
        id: profileActionsDialog
        objectName: "profileActionsDialog"
        anchors.centerIn: Overlay.overlay
        width: Math.min(880, root.width - 48); height: Math.min(720, root.height - 48)
        title: profileActions.mode === "bulk" ? "Selected profile actions" : profileActions.mode === "restore" ? "Restore profile archive" : "Profile archives"
        contentItem: ProfileActionsPanel { id: profileActions; objectName: "profileActionsPanel" }
        footer: Item {
            height: 56
            PrimaryButton { text: "Close"; secondary: true; anchors.right: parent.right; anchors.rightMargin: 20; onClicked: profileActionsDialog.close() }
        }
    }

    readonly property var chosen: operationsBridge.selectedProfiles === "" ? [] : operationsBridge.selectedProfiles.split("\n")
    function toggleAll(selected) {
        var names = profilesBridge.visibleNames()
        for (var i = 0; i < names.length; ++i) operationsBridge.selectProfile(names[i], selected)
    }
    Menu {
        id: moreMenu
        parent: moreButton; y: moreButton.height
        MenuItem { text: "Create several profiles"; enabled: importButtonState.allowed && !appState.cloudEnabled; onTriggered: batchDialog.openNew() }
        MenuItem { text: "Import account list"; enabled: importButtonState.allowed; onTriggered: importDialog.open() }
        MenuItem { text: appState.cloudEnabled ? "Restore archive (local workspace only)" : "Restore archive"; enabled: importButtonState.allowed && !appState.cloudEnabled; onTriggered: { profileActions.mode = "restore"; profileActionsDialog.open() } }
        MenuItem { text: "Deleted profiles"; visible: !appState.cloudEnabled; height: visible ? implicitHeight : 0; onTriggered: trashDialog.open() }
        MenuSeparator {}
        MenuItem { text: "Shared variables"; onTriggered: variablesDialog.open() }
        MenuItem { text: "Tag presets"; enabled: importButtonState.allowed; onTriggered: root.openTagsModal() }
    }
    TrashDialog { id: trashDialog }
    BulkEditDialog { id: bulkEditDialog }
    QtObject { id: importButtonState; readonly property bool allowed: profilesBridge.canManage && !profilesBridge.busy }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader { Layout.fillWidth: true; height: 64; title: "Profiles"; subtitle: "Each profile keeps its own cookies, fingerprint and proxy" }
            PrimaryButton { id: moreButton; objectName: "profilesMore"; text: "More ways to add"; secondary: true; onClicked: moreMenu.open() }
            PlainComboBox {
                id: newProfileEngine
                objectName: "newProfileEngine"
                Layout.preferredWidth: 150
                model: ["Camoufox", "CloakBrowser", "Glint (preview)"]
                currentIndex: ["camoufox", "cloakbrowser", "native"].indexOf(browserSettingsBridge.engine)
                Accessible.name: "New profile engine"
                enabled: profilesBridge.canManage && !profilesBridge.busy
            }
            PrimaryButton { text: "New Profile"; icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: profilesBridge.createProfile(["camoufox", "cloakbrowser", "native"][newProfileEngine.currentIndex]) }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 42; spacing: 10
            visible: root.chosen.length === 0
            SearchBox { id: search; Layout.preferredWidth: 340; Layout.preferredHeight: 40; placeholder: "Search profiles, tags, notes or proxies"; onTextChanged: profilesBridge.setSearch(text) }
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
                        text: model.name + "  " + model.count
                        color: model.selected ? Theme.sidebarText : Theme.muted
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                    }
                    MouseArea { id: tagMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: profilesBridge.setStageFilter(model.name) }
                }
            }
        }
        Rectangle {
            objectName: "profileSelectionBar"
            Layout.fillWidth: true; Layout.preferredHeight: 42
            visible: root.chosen.length > 0
            radius: Theme.radiusSm; color: Theme.sidebar
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 5; spacing: 6
                Text { Layout.fillWidth: true; text: root.chosen.length + " selected"; color: Theme.sidebarText; font.pixelSize: 13; font.weight: Font.DemiBold }
                PrimaryButton { objectName: "openSelected"; Layout.preferredHeight: 32; text: "Open"; icon: "play"; enabled: profilesBridge.canRun; onClicked: profilesBridge.startProfiles(root.chosen) }
                PrimaryButton { objectName: "stopSelected"; Layout.preferredHeight: 32; text: "Stop"; icon: "stop"; secondary: true; onClicked: profilesBridge.stopProfiles(root.chosen) }
                PrimaryButton { Layout.preferredHeight: 32; text: "Run scenario"; secondary: true; enabled: scenariosBridge.canRun; onClicked: appState.setPage("ScenarioRuns") }
                PrimaryButton { objectName: "tagSelected"; visible: !appState.cloudEnabled; Layout.preferredHeight: 32; text: "Tag"; secondary: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: bulkEditDialog.openFor("tag", root.chosen) }
                PrimaryButton { objectName: "proxySelected"; visible: !appState.cloudEnabled; Layout.preferredHeight: 32; text: "Proxy"; secondary: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: bulkEditDialog.openFor("proxy", root.chosen) }
                PrimaryButton { objectName: "deleteSelected"; visible: !appState.cloudEnabled; Layout.preferredHeight: 32; text: "Delete"; secondary: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: root.confirmDeleteMany(root.chosen.slice()) }
                PrimaryButton { id: selectedActionsButton; Layout.preferredHeight: 32; text: "More"; secondary: true; onClicked: selectedActionsMenu.open() }
                PrimaryButton { objectName: "clearSelection"; Layout.preferredHeight: 32; text: "Clear"; secondary: true; onClicked: operationsBridge.clearSelection() }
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
                        Accessible.name: "Select all shown profiles"
                        onClicked: {
                            root.toggleAll(checkState === Qt.Checked)
                            checkState = Qt.binding(function() { return root.chosen.length === 0 ? Qt.Unchecked : root.chosen.length >= profileList.count ? Qt.Checked : Qt.PartiallyChecked })
                        }
                    }
                    Heading { Layout.fillWidth: true; Layout.minimumWidth: 110; text: "Name" }
                    Heading { Layout.preferredWidth: headerColumns.browser; text: "Browser" }
                    Heading { Layout.preferredWidth: headerColumns.proxy; text: "Proxy" }
                    Heading { visible: headerColumns.health > 0; Layout.preferredWidth: headerColumns.health; text: "Health" }
                    Heading { Layout.preferredWidth: headerColumns.status; text: "Status" }
                    Heading { Layout.preferredWidth: headerColumns.actions; text: profileList.count + (profileList.count === 1 ? " profile" : " profiles"); horizontalAlignment: Text.AlignRight }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            }
            ListView {
                id: profileList
                objectName: "profileList"
                x: 1; y: tableHeader.visible ? 39 : 1
                width: parent.width - 2; height: parent.height - y - 1
                EmptyState { anchors.centerIn: parent; width: Math.min(360, parent.width); visible: profileList.count === 0 && !profilesBridge.loading; title: search.text ? "No matching profiles" : "Your first profile starts here"; description: search.text ? "Try a different name, tag or proxy." : "Create a browser profile or import existing accounts."; icon: "user" }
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
        function openNew() { error = ""; open() }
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
            Text { text: "Create several profiles"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                FormField { id: batchName; objectName: "batchName"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Name"; placeholder: "Shop: becomes Shop 01, Shop 02" }
                FormField { id: batchTag; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Tag"; placeholder: "Optional" }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 7
                    Text { text: "Browser"; color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { id: batchEngine; Layout.fillWidth: true; Layout.preferredHeight: 40; model: ["Camoufox", "CloakBrowser", "Glint (preview)"]; Accessible.name: "Browser" }
                }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 7
                    Text { text: "Proxies"; color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { objectName: "batchSource"; Layout.fillWidth: true; Layout.preferredHeight: 40; model: ["Without proxies", "Paste a list, one per profile", "Free proxies of a group"]; currentIndex: batchDialog.source; onActivated: function(index) { batchDialog.source = index; batchDialog.error = "" } Accessible.name: "Proxies" }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                visible: batchDialog.source !== 1
                FormField { id: batchCount; objectName: "batchCount"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "How many"; text: "10" }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 7
                    opacity: batchDialog.source === 2 ? 1 : 0; enabled: batchDialog.source === 2
                    Text { text: "Proxy group"; color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    PlainComboBox { id: batchPool; Layout.fillWidth: true; Layout.preferredHeight: 40; model: proxiesBridge.poolsModel; textRole: "name"; displayText: currentText === "All pools" ? "Choose a group" : currentText; Accessible.name: "Proxy group" }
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
            Text { objectName: "batchError"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: batchDialog.error; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12 }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Item { Layout.fillWidth: true }
                PrimaryButton { text: "Cancel"; secondary: true; onClicked: batchDialog.close() }
                PrimaryButton {
                    objectName: "batchCreate"
                    text: batchDialog.total > 0 ? "Create " + batchDialog.total : "Create"
                    icon: "plus"
                    enabled: importButtonState.allowed
                    onClicked: profilesBridge.createProfiles(JSON.stringify({
                        name: batchName.text, tag: batchTag.text, count: batchCount.text, engine: ["camoufox", "cloakbrowser", "native"][batchEngine.currentIndex],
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
        width: Math.min(900, root.width - 80)
        height: Math.min(680, root.height - 80)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: "Import Profiles"; color: Theme.text; font.pixelSize: 24; font.weight: Font.DemiBold }
            FormField { id: importTemplate; objectName: "importTemplate"; width: parent.width; label: "Account parse template"; text: "{email};{password};{secret_key};{extra};{twofa_url}" }
            Row {
                width: parent.width
                spacing: 12
                FormField { id: importTag; width: (parent.width - 12) / 2; label: "Default tag" }
                Rectangle {
                    width: (parent.width - 12) / 2
                    height: 62
                    color: "transparent"
                    Text { text: "Proxy pool"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                    Rectangle {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                        height: 40; radius: Theme.radiusSm; color: Theme.subtle; border.color: Theme.border
                        PlainComboBox {
                            id: importProxyPool
                            objectName: "importProxyPool"
                            anchors.fill: parent
                            anchors.margins: 6
                            model: proxiesBridge.poolsModel
                            textRole: "name"
                            background: Item {}
                            contentItem: Text { text: importProxyPool.displayText || "Default"; textFormat: Text.PlainText; color: Theme.text; verticalAlignment: Text.AlignVCenter; font.pixelSize: 13 }
                        }
                    }
                }
            }
            Text { text: "Profiles, one per line"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
            Rectangle {
                width: parent.width
                height: parent.height - 230
                radius: 14
                color: Theme.subtle
                border.color: Theme.border
                TextArea {
                    id: importLines
                    objectName: "importLines"
                    anchors.fill: parent
                    anchors.margins: 12
                    color: Theme.text
                    placeholderText: "user@example.com;pass123;SECRET;note;https://2fa.example.com/"
                    placeholderTextColor: Theme.dim
                    background: Item {}
                    font.pixelSize: 13
                }
            }
            Row {
                spacing: 10
                PrimaryButton {
                    width: 120
                    text: "Import"
                    objectName: "importSubmit"
                    icon: "save"
                    enabled: profilesBridge.canManage && !profilesBridge.busy
                    onClicked: {
                        profilesBridge.importProfiles(importLines.text, importTemplate.text, importTag.text, importProxyPool.currentText === "All pools" ? "" : importProxyPool.currentText)
                    }
                }
                PrimaryButton { width: 100; text: "Cancel"; secondary: true; onClicked: importDialog.close() }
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
                Text { text: "Profile Tags"; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 40; text: ""; icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: tagCreateDialog.open() }
            }
            Text { width: parent.width - 44; text: "Create tags here, then assign them in profile settings."; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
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
            Text { text: "New Tag"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: tagName; width: parent.width - 44; label: "Tag name" }
            Row {
                spacing: 10
                PrimaryButton { width: 110; text: "Create"; icon: "plus"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: { settingsBridge.addStage(tagName.text); profilesBridge.refresh(); tagCreateDialog.close() } }
                PrimaryButton { width: 100; text: "Cancel"; secondary: true; onClicked: tagCreateDialog.close() }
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
                    ProfileTab { title: "General"; tabId: "profile" }
                    ProfileTab { title: "Fingerprint"; tabId: "fingerprint" }
                    ProfileTab { title: "Cookies"; tabId: "cookies"; visible: profilesBridge.canEditCookies }
                    ProfileTab { title: "Extensions"; tabId: "extensions" }
                        ProfileTab { title: "Variables"; tabId: "variables" }
                    ProfileTab { title: "Advanced"; tabId: "browser" }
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
                            SectionTitle { text: "General" }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editName; objectName: "profileName"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Name" }
                                FormField { id: editStage; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Tag"; placeholder: "For example: shop" }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 7
                                visible: !appState.cloudEnabled || root.teamNotes
                                Text { visible: root.teamNotes; text: "State"; color: Theme.dim; font.pixelSize: 11; font.bold: true }
                                PlainComboBox { id: editLabel; objectName: "profileState"; visible: root.teamNotes; Layout.fillWidth: true; model: ["No state", "New", "Warming up", "Ready", "Needs a check", "Blocked"]; Accessible.name: "State" }
                                Text { text: root.teamNotes ? "Note for the team" : "Note"; color: Theme.dim; font.pixelSize: 11; font.bold: true }
                                CodeEditor {
                                    Layout.fillWidth: true; Layout.preferredHeight: 74
                                    ScrollView {
                                        anchors.fill: parent; anchors.margins: 4; clip: true
                                        TextArea { id: editNote; objectName: "profileNote"; color: Theme.text; placeholderText: root.teamNotes ? "Everyone with access to the profile sees it. No passwords here." : "Anything to remember. Shown in the list, stays on this computer."; placeholderTextColor: Theme.dim; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; font.pixelSize: 13; background: Item {} Accessible.name: "Note" }
                                    }
                                }
                            }
                            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                            SectionTitle { text: "Proxy" }
                            PlainComboBox { id: editProxyChoice; objectName: "profileProxyChoice"; Layout.fillWidth: true; model: root.proxyChoices; textRole: "label"; onActivated: root.proxyReport = ({}) }
                            FormField {
                                id: editProxy; objectName: "profileProxy"; Layout.fillWidth: true
                                visible: editProxyChoice.currentIndex <= 0
                                label: "Address"; placeholder: "host:port:user:password or socks5://user:password@host:port"
                                onTextChanged: root.proxyReport = ({})
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 12
                                PrimaryButton {
                                    objectName: "checkProfileProxy"
                                    text: root.proxyReport.pending ? "Checking..." : "Check proxy"; secondary: true
                                    enabled: !root.proxyReport.pending && root.proxyText() !== ""
                                    onClicked: { root.proxyReport = ({ pending: true }); profilesBridge.checkProxy(root.proxyText()) }
                                }
                                Text {
                                    objectName: "profileProxyResult"
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 13
                                    text: root.proxyReport.message || (root.proxyText() === "" ? "Without a proxy, sites see your own address." : "")
                                    color: root.proxyReport.ok === true ? Theme.success : root.proxyReport.ok === false ? Theme.danger : Theme.muted
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 16
                            visible: root.profileSettingsTab === "fingerprint"
                            SectionTitle { text: "Fingerprint" }
                            Hint { Layout.fillWidth: true; text: "Leave fields empty for a consistent automatic fingerprint: language and timezone follow the proxy's country, hardware stays the same for this profile. Change a value only when a site requires it." }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editLocale; objectName: "profileLocale"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Language"; placeholder: "Automatic, or pl-PL" }
                                FormField { id: editTimezone; objectName: "profileTimezone"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Timezone"; placeholder: "Automatic, or Europe/Warsaw" }
                            }
                            Hint { visible: root.editingEngine === "native"; Layout.fillWidth: true; text: "Each Glint profile has its own processor, memory, text rendering, graphics card and display scale, chosen once. Profiles made before Glint 1.1 keep the card and screen of this computer." }
                            RowLayout {
                                visible: root.editingEngine !== "native"
                                Layout.fillWidth: true; spacing: 14
                                FormField { id: editWebgl; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Graphics vendor"; placeholder: "Automatic" }
                                FormField { id: editCpu; objectName: "profileCpu"; Layout.fillWidth: true; Layout.preferredWidth: 1; label: "Processor cores"; placeholder: "Automatic, or 8" }
                            }
                            FormField { id: editUserAgent; visible: root.editingEngine !== "native"; Layout.fillWidth: true; label: "User agent"; placeholder: "Automatic (recommended: must match the browser version)" }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "cookies" && profilesBridge.canEditCookies
                            SectionTitle { text: "Cookies" }
                            Hint { Layout.fillWidth: true; text: "Paste an export to replace every cookie of this profile: JSON from another browser or an extension such as EditThisCookie or Cookie-Editor, or a cookies.txt file. The browser starts briefly to apply it. Encrypted values shown here cannot be reused." }
                            CodeEditor { Layout.fillWidth: true; Layout.preferredHeight: 380
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileCookiesJson; objectName: "cookieEditor"; enabled: !root.cookiesLoading; placeholderText: root.cookiesLoading ? "Loading cookies..." : ""; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} } }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "extensions"
                            SectionTitle { text: "Extensions" }
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length === 0; text: "No extensions for " + root.engineLabel + " yet. Add them on the Extensions page." }
                            PlainCheckBox {
                                objectName: "ownExtensions"
                                visible: root.extensionRows.length > 0
                                text: "Choose extensions for this profile"
                                checked: root.ownExtensions
                                onToggled: root.ownExtensions = checked
                            }
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length > 0; text: root.ownExtensions ? "Only the extensions marked here are loaded, whatever the Extensions page says. New ones are not added by themselves." : "This profile loads the extensions switched on at the Extensions page." }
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
                            Hint { Layout.fillWidth: true; visible: root.extensionRows.length > 0; text: "Changes apply the next time this profile opens." }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "variables"
                            SectionTitle { text: "Variables" }
                            Hint { Layout.fillWidth: true; text: "Values this profile passes to scenarios, as a JSON object. Use them in steps as {{name}}." }
                            CodeEditor { Layout.fillWidth: true; Layout.preferredHeight: 380
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileVarsJson; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} } }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 12
                            visible: root.profileSettingsTab === "browser"
                            RowLayout {
                                Layout.fillWidth: true
                                SectionTitle { Layout.fillWidth: true; text: "Advanced" }
                                PrimaryButton {
                                    objectName: "nativePinEnvironment"
                                    visible: root.editingEngine === "native"
                                    text: "Pin environment"; secondary: true
                                    enabled: profilesBridge.canManage && !profilesBridge.busy
                                    tooltip: "Copy requested viewport, locale, media and privacy values into this draft. Permissions, binaries and headers are not copied. Save to apply."
                                    onClicked: {
                                        var prepared = profilesBridge.pinNativeProfileDefaultsJson(profileBrowserSettingsJson.text)
                                        if (prepared !== "") profileBrowserSettingsJson.text = prepared
                                    }
                                }
                            }
                            Hint { Layout.fillWidth: true; text: "Every " + root.engineLabel + " setting of this profile as JSON. Settings that are not listed follow the Browser engines page." }
                            CodeEditor { Layout.fillWidth: true; Layout.preferredHeight: 370
                                ScrollView { anchors.fill: parent; anchors.margins: 10; clip: true; TextArea { id: profileBrowserSettingsJson; objectName: "profileBrowserSettingsEditor"; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} wrapMode: TextArea.Wrap } }
                            }
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                RowLayout {
                    Layout.fillWidth: true; Layout.margins: 14; Layout.leftMargin: 24; spacing: 8
                    Text { objectName: "profileFormError"; Layout.fillWidth: true; text: root.formError; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12; wrapMode: Text.WordWrap }
                    PrimaryButton { visible: root.profileSettingsTab === "cookies"; text: "Reload"; secondary: true; enabled: !root.cookiesLoading; onClicked: { root.cookiesLoading = true; profilesBridge.loadCookies(root.editingProfile) } }
                    PrimaryButton { text: "Cancel"; secondary: true; onClicked: profileDialog.close() }
                    PrimaryButton {
                        objectName: root.profileSettingsTab === "browser" ? "profileBrowserSettingsSave" : root.profileSettingsTab === "cookies" ? "cookieSave" : "profileSave"
                        text: root.profileSettingsTab === "cookies" ? "Replace cookies" : "Save"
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
                Text { text: "Variables on this computer"; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 104; text: "Close"; secondary: true; onClicked: variablesDialog.close() }
            }
            RowLayout {
                width: parent.width
                height: parent.height - 54
                spacing: 16
                ListView {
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
                        Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 24; text: "[" + model.type + "] " + model.key + ": " + model.value; color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                        MouseArea { anchors.fill: parent; onClicked: { sharedKey.text = model.key; sharedType.text = model.type; sharedValue.text = settingsBridge.getVariable(model.key).value || "" } }
                    }
                }
                Column {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14
                    FormField { id: sharedKey; width: parent.width; label: "Key" }
                    Row {
                        width: parent.width
                        spacing: 10
                        PrimaryButton { width: (parent.width - 20) / 3; text: "string"; secondary: sharedType.text !== "string"; onClicked: sharedType.text = "string" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: "number"; secondary: sharedType.text !== "number"; onClicked: sharedType.text = "number" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: "list"; secondary: sharedType.text !== "list"; onClicked: sharedType.text = "list" }
                    }
                    FormField { id: sharedType; visible: false; text: "string" }
                    Text { text: "Value"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                    Rectangle { width: parent.width; height: 190; radius: Theme.radiusSm; color: Theme.subtle; border.color: Theme.border
                        TextArea { id: sharedValue; anchors.fill: parent; anchors.margins: 10; color: Theme.text; placeholderText: "Value or one list item per line"; placeholderTextColor: Theme.dim; background: Item {} wrapMode: TextArea.Wrap; font.pixelSize: 13 }
                    }
                    Row {
                        spacing: 10
                        PrimaryButton { width: 130; text: "Save"; icon: "save"; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: settingsBridge.saveVariable(sharedKey.text, sharedType.text, sharedValue.text) }
                        PrimaryButton { width: 110; text: "Delete"; danger: true; enabled: profilesBridge.canManage && !profilesBridge.busy; onClicked: settingsBridge.deleteVariable(sharedKey.text) }
                    }
                }
            }
        }
    }

    Menu {
        id: profileMenu
        MenuItem { text: "Open browser"; enabled: !!root.contextActions.startAllowed; onTriggered: profilesBridge.startProfile(root.contextProfile) }
        MenuItem { text: "Stop browser"; visible: !!root.contextActions.stopAllowed; onTriggered: profilesBridge.stopProfile(root.contextProfile) }
        MenuItem { text: "Run scenario..."; enabled: !!root.contextActions.startAllowed; onTriggered: operationsBridge.prepareRun(root.contextProfile) }
        MenuSeparator {}
        MenuItem { text: "Profile settings"; enabled: !!root.contextActions.editAllowed; onTriggered: root.openProfileModal(root.contextProfile) }
        MenuItem { text: "Profile health check"; enabled: !!root.contextActions.startAllowed; onTriggered: profilesBridge.runHealthCheck(root.contextProfile) }
        MenuItem {
            text: "Unlock profile"
            visible: root.contextActions.status === "Locked"
            enabled: !!root.contextActions.unlockAllowed
            onTriggered: {
                var name = root.contextProfile
                confirmDialog.ask('Unlock "' + name + '"? Confirm its browser has stopped on all devices.',
                                  function() { profilesBridge.forceUnlockProfile(name) }, "Unlock")
            }
        }
        MenuSeparator {}
        MenuItem { text: "Delete profile"; enabled: !!root.contextActions.deleteAllowed; onTriggered: root.confirmDelete(root.contextProfile) }
    }
}
