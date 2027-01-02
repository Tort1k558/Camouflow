import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import theme 1.0
import "../components"

Item {
    id: root
    property var bridge: typeof proxiesBridge !== "undefined" ? proxiesBridge : null
    property bool filtersActive: bridge && (bridge.proxyQuery.length > 0 || bridge.proxyStatus.length > 0)
    readonly property var filterStatuses: ["", "active", "reachable", "unchecked", "checking", "failed", "quarantined"]
    ConfirmDialog { id: confirmDialog }
    component Chip: Rectangle {
        id: chip
        property string label: ""
        property string count: ""
        property string badge: ""
        property bool selected: false
        signal clicked()
        width: chipRow.implicitWidth + 24; height: 34; radius: 17
        color: selected ? Theme.sidebar : chipMouse.containsMouse ? Theme.subtle : "transparent"
        border.color: selected ? Theme.sidebar : Theme.border
        Row {
            id: chipRow
            anchors.centerIn: parent; spacing: 7
            Text { text: chip.label; textFormat: Text.PlainText; color: chip.selected ? Theme.sidebarText : Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold }
            Text { text: chip.count; color: chip.selected ? Theme.sidebarText : Theme.dim; font.pixelSize: 12 }
            Text { visible: chip.badge !== ""; text: chip.badge; color: chip.selected ? Theme.primary : Theme.primaryLight; font.pixelSize: 11 }
        }
        MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
    }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader {
                Layout.fillWidth: true; height: 64; title: qsTr("Proxies")
                subtitle: !root.bridge || !root.bridge.hasProxies ? qsTr("Add proxies here, then assign them in profile settings")
                          : root.bridge.active + qsTr(" working") + (root.bridge.failed > 0 ? ", " + root.bridge.failed + qsTr(" failed") : "") + (root.bridge.unchecked > 0 ? ", " + root.bridge.unchecked + qsTr(" not checked") : "") + (root.bridge.checking > 0 ? qsTr(", checking ") + root.bridge.checking : "")
            }
            PrimaryButton { objectName: "checkAllProxies"; text: root.bridge && root.bridge.checking > 0 ? qsTr("Checking...") : qsTr("Check all"); icon: "refresh"; secondary: true; visible: root.bridge && root.bridge.hasProxies; enabled: root.bridge && root.bridge.canRun && root.bridge.checking === 0; onClicked: root.bridge.checkAll() }
            PrimaryButton { objectName: "importProxies"; text: qsTr("Add proxies"); icon: "plus"; enabled: root.bridge && root.bridge.canManage; onClicked: proxyImportDialog.open() }
        }
        Rectangle {
            objectName: "proxyPartners"
            Layout.fillWidth: true
            visible: root.bridge && root.bridge.partners.length > 0
            implicitHeight: partnerRow.implicitHeight + 20
            radius: Theme.radius; color: Theme.card; border.color: Theme.border
            RowLayout {
                id: partnerRow
                anchors.fill: parent; anchors.margins: 10; anchors.leftMargin: 16; spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 2
                    Text { text: qsTr("Need proxies?"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Text { Layout.fillWidth: true; text: qsTr("Partner links. CamouFlow may earn a commission. Links open in your browser."); color: Theme.dim; font.pixelSize: 11; elide: Text.ElideRight }
                }
                Repeater {
                    model: root.bridge ? root.bridge.partners : []
                    delegate: PrimaryButton {
                        required property var modelData
                        required property int index
                        text: modelData.note ? modelData.name + " · " + modelData.note : modelData.name
                        secondary: true
                        onClicked: root.bridge.openPartner(index)
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 42; spacing: 10
            visible: root.bridge && root.bridge.selectedCount === 0
            SearchBox {
                objectName: "proxySearch"
                Layout.preferredWidth: 300; Layout.preferredHeight: 40
                placeholder: qsTr("Search name, address or location")
                text: root.bridge ? root.bridge.proxyQuery : ""
                onTextChanged: if (root.bridge) root.bridge.setProxyFilters(text, root.bridge.proxyStatus)
            }
            PlainComboBox {
                objectName: "proxyStatusFilter"
                Layout.preferredWidth: 160; Layout.preferredHeight: 40
                model: ["All statuses", "Active (internet)", "Reachable (port)", "Unchecked", "Checking", "Failed", "Quarantined"]
                currentIndex: root.bridge ? Math.max(0, root.filterStatuses.indexOf(root.bridge.proxyStatus)) : 0
                onActivated: if (root.bridge) root.bridge.setProxyFilters(root.bridge.proxyQuery, root.filterStatuses[currentIndex])
            }
            PrimaryButton { text: qsTr("Reset"); secondary: true; visible: root.filtersActive; onClicked: root.bridge.setProxyFilters("", "") }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: 34
                orientation: ListView.Horizontal; spacing: 6; clip: true
                model: root.bridge ? root.bridge.poolsModel : null
                delegate: Chip {
                    label: model.name === "All pools" ? qsTr("All groups") : model.name === "Default" ? qsTr("Default") : model.name
                    count: model.total
                    badge: model.source === "shared" ? "shared" : model.source === "global" ? "global" : ""
                    selected: model.selected
                    onClicked: if (root.bridge) root.bridge.selectPool(model.name)
                }
            }
            PrimaryButton { text: qsTr("Group"); secondary: true; onClicked: groupMenu.popup() }
        }
        Rectangle {
            objectName: "proxySelectionBar"
            visible: root.bridge && root.bridge.selectedCount > 0
            Layout.fillWidth: true; Layout.preferredHeight: 42
            radius: Theme.radiusSm; color: Theme.sidebar
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 5; spacing: 6
                Text { Layout.fillWidth: true; text: qsTr("Selected: ") + (root.bridge ? root.bridge.selectedCount : 0); color: Theme.sidebarText; font.pixelSize: 13; font.weight: Font.DemiBold }
                PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Unassign from profiles"); secondary: true; enabled: root.bridge && root.bridge.canManage; onClicked: confirmDialog.ask(qsTr("Take the selected proxies away from their profiles? Without a proxy sites see the address of this computer."), function() { root.bridge.releaseSelected() }, qsTr("Unassign")) }
                PrimaryButton { objectName: "quarantineRelease"; Layout.preferredHeight: 32; text: qsTr("Remove quarantine"); secondary: true; visible: root.bridge && root.bridge.canReleaseQuarantine; enabled: visible; onClicked: root.bridge.releaseQuarantineSelected() }
                PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Delete"); danger: true; enabled: root.bridge && root.bridge.canAdmin; onClicked: confirmDialog.ask(qsTr("Delete the selected proxies? This action cannot be undone."), function() { root.bridge.removeSelected() }) }
                PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Clear selection"); secondary: true; onClicked: root.bridge.clearSelection() }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: Theme.radius; color: Theme.card; border.color: Theme.border; clip: true
            Item {
                id: header
                x: 1; y: 1; width: parent.width - 2; height: 38
                visible: proxyList.count > 0
                readonly property bool wide: width >= 1050
                readonly property bool tight: width < 880
                component Heading: Text { color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 14
                    PlainCheckBox {
                        objectName: "selectAllProxies"
                        readonly property int marked: root.bridge ? root.bridge.shownSelected : 0
                        readonly property int wanted: marked === 0 ? Qt.Unchecked : marked >= proxyList.count ? Qt.Checked : Qt.PartiallyChecked
                        Layout.preferredWidth: 30
                        tristate: true
                        checkState: wanted
                        nextCheckState: function() { return checkState === Qt.Checked ? Qt.Unchecked : Qt.Checked }
                        Accessible.name: qsTr("Select all shown proxies")
                        onClicked: {
                            root.bridge.selectShown(checkState === Qt.Checked)
                            checkState = Qt.binding(function() { return wanted })
                        }
                    }
                    Heading { Layout.preferredWidth: header.wide ? 170 : header.tight ? 110 : 120; text: qsTr("Name") }
                    Heading { Layout.fillWidth: true; Layout.minimumWidth: header.tight ? 110 : 130; text: qsTr("Address") }
                    Heading { visible: header.wide; Layout.preferredWidth: 140; text: qsTr("Location") }
                    Heading { Layout.preferredWidth: header.wide ? 60 : header.tight ? 48 : 52; text: qsTr("Speed"); horizontalAlignment: Text.AlignRight }
                    Heading { Layout.preferredWidth: header.tight ? 136 : 204; text: qsTr("Status") }
                    Heading { Layout.fillWidth: true; Layout.minimumWidth: header.tight ? 216 : 150; Layout.preferredWidth: header.tight ? 216 : 220; Layout.maximumWidth: header.tight ? 216 : 220; text: proxyList.count + (proxyList.count === 1 ? qsTr(" proxy") : qsTr(" proxies")); horizontalAlignment: Text.AlignRight }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            }
            ListView {
                id: proxyList
                objectName: "proxyList"
                x: 1; y: header.visible ? 39 : 1; width: parent.width - 2; height: parent.height - y - 1
                BusyIndicator { anchors.centerIn: parent; running: root.bridge && root.bridge.loading && proxyList.count === 0; visible: running }
                EmptyState { anchors.centerIn: parent; width: Math.min(400, parent.width); visible: proxyList.count === 0 && root.bridge && !root.bridge.loading; title: root.filtersActive ? qsTr("No matching proxies") : qsTr("No proxies yet"); description: root.filtersActive ? qsTr("Change the search or reset filters.") : qsTr("With a proxy a profile gets its own address, and without one sites see yours. Proxies are bought from a provider: press Add proxies and paste the lines it gives you."); icon: "network" }
                model: root.bridge ? root.bridge.model : null
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: ProxyRow {
                    width: ListView.view.width
                    last: model.index === proxyList.count - 1
                    pool: model.pool
                    proxyIndex: model.index
                    name: model.name
                    location: model.location
                    address: model.address
                    type: model.type
                    latency: model.latency
                    status: model.status
                    error: model.error
                        network: model.network || ""; owner: model.owner || ""
                    accent: model.accent
                    selected: model.selected
                    canRun: root.bridge.canRun
                    canManage: root.bridge.canManage
                    canAdmin: root.bridge.canAdmin
                    readonly property string proxyValue: ipChangeBridge.shownProxy(model.pool, model.index)
                    changesIp: ipChangeBridge.revision >= 0 && ipChangeBridge.linkFor(proxyValue) !== ""
                    changingIp: ipChangeBridge.revision >= 0 && ipChangeBridge.isRunning(proxyValue)
                    onChangeIpClicked: ipChangeBridge.change(root.bridge.getProxy(model.pool, model.index).value || "")
                    onSelectionToggled: function(pool, index, selected) {
                        if (root.bridge) root.bridge.setProxySelected(pool, index, selected)
                    }
                    onSettingsClicked: function(pool, index) {
                        if (!root.bridge || !root.bridge.canManage) return
                        var payload = root.bridge ? root.bridge.getProxy(pool, index) : {}
                        if (!payload.value) return
                        proxyEditDialog.proxyId = payload.id || "local"
                        proxyEditPool.text = payload.pool || pool
                        proxyEditIndex.text = String(payload.index !== undefined ? payload.index : index)
                        proxyEditName.text = payload.name || ""
                        proxyEditValue.text = payload.value || ""
                        proxyEditDialog.valueBefore = payload.value || ""
                        proxyEditLink.text = ipChangeBridge.linkFor(proxyEditDialog.valueBefore)
                        proxyEditDialog.open()
                    }
                    onCheckClicked: function(pool, index) {
                        if (root.bridge && root.bridge.canRun) root.bridge.checkProxy(pool, index)
                    }
                    onDeleteClicked: function(pool, index) {
                        if (!root.bridge || !root.bridge.canAdmin) return
                        var payload = root.bridge.getProxy(pool, index)
                        if (!payload.value) return
                        var proxyId = payload.id || "local"
                        confirmDialog.ask(qsTr("Delete this proxy? This action cannot be undone."), function() { root.bridge.deleteProxy(pool, index, proxyId) })
                    }
                }
            }
        }
    }
    PlainMenu {
        id: groupMenu
        PlainMenuItem { text: qsTr("New group"); enabled: root.bridge && root.bridge.canManage; onTriggered: { poolNameInput.text = ""; poolDialog.mode = "new"; poolDialog.open() } }
        PlainMenuSeparator {}
        PlainMenuItem { text: qsTr("Share with another team"); enabled: root.bridge && root.bridge.selectedPool && root.bridge.canManage; onTriggered: { shareSlug.text = ""; shareDialog.open() } }
        PlainMenuItem { text: qsTr("Rename group"); enabled: root.bridge && root.bridge.selectedPool && root.bridge.canManage; onTriggered: { poolNameInput.text = root.bridge.selectedPool; poolDialog.mode = "rename"; poolDialog.open() } }
        PlainMenuSeparator {}
        PlainMenuItem { danger: true; text: qsTr("Delete group"); enabled: root.bridge && root.bridge.selectedPool && root.bridge.canAdmin; onTriggered: confirmDialog.ask(qsTr('Delete group "') + root.bridge.selectedPool + qsTr('" and its proxies?'), function() { root.bridge.deleteSelectedPool() }) }
    }
    WorkspaceDialog {
        id: proxyImportDialog
        objectName: "proxyImportDialog"
        property bool unread: false
        onOpened: unread = false
        anchors.centerIn: Overlay.overlay
        width: Math.min(640, root.width - 48); height: 440; padding: 0
        background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: ColumnLayout {
            anchors.fill: parent; anchors.margins: 22; spacing: 12
            Text { text: qsTr("Add proxies"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12
                text: qsTr("One per line, in the format your provider gives. HTTP or SOCKS5 is recognized by itself. They go to ") + (root.bridge && root.bridge.selectedPool ? qsTr("the group \"") + (root.bridge.selectedPool === "Default" ? qsTr("Default") : root.bridge.selectedPool) + "\"." : qsTr("the Default group.")) }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                ScrollView {
                    anchors.fill: parent; anchors.margins: 10; clip: true
                    TextArea { id: proxyInput; objectName: "proxyInput"; color: Theme.text; placeholderText: "203.0.113.10:1080:user:password\nhttp://user:password@203.0.113.11:8080"; placeholderTextColor: Theme.dim; background: Item {} font.family: Theme.monoFamily; font.pixelSize: 12 }
                }
            }
            Text { objectName: "proxyUnread"; Layout.fillWidth: true; visible: proxyImportDialog.unread; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12; text: language.shown(root.bridge ? root.bridge.whyUnread(proxyInput.text) : "", language.current) }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Item { Layout.fillWidth: true }
                PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: proxyImportDialog.close() }
                PrimaryButton { objectName: "confirmImport"; text: qsTr("Add and check"); enabled: root.bridge && root.bridge.canManage && proxyInput.text.trim() !== ""; onClicked: {
                    var left = root.bridge.addProxies(ipChangeBridge.takeLinks(proxyInput.text))
                    proxyInput.text = left; proxyImportDialog.unread = left !== ""
                    if (left === "") proxyImportDialog.close()
                    root.bridge.checkUnchecked()
                } }
            }
        }
    }
    WorkspaceDialog {
        id: poolDialog
        objectName: "poolDialog"
        property string mode: "new"
        modal: true
        width: 420; height: 210
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: 18; border.color: Theme.border }
        contentItem: Column { anchors.fill: parent; anchors.margins: 22; spacing: 16
            Text { text: poolDialog.mode === "rename" ? qsTr("Rename proxy group") : qsTr("New proxy group"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: poolNameInput; width: parent.width; label: qsTr("Group name"); placeholder: qsTr("US residential") }
            Row { spacing: 10
                PrimaryButton { width: 120; text: qsTr("Save"); icon: "save"; enabled: root.bridge && root.bridge.canManage; onClicked: { if (root.bridge) { if (poolDialog.mode === "rename") root.bridge.renameSelectedPool(poolNameInput.text); else root.bridge.createPool(poolNameInput.text) } poolDialog.close() } }
                PrimaryButton { width: 120; text: qsTr("Cancel"); secondary: true; onClicked: poolDialog.close() }
            }
        }
    }

    WorkspaceDialog {
        id: proxyEditDialog
        property string proxyId: ""
        property string valueBefore: ""
        property bool wrong: false
        onOpened: wrong = false
        objectName: "proxyEditDialog"
        modal: true
        width: 560
        height: wrong ? 436 : 404
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: 18; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: qsTr("Proxy Settings"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: proxyEditPool; visible: false; width: parent.width; label: qsTr("Pool") }
            FormField { id: proxyEditIndex; visible: false; width: parent.width; label: qsTr("Index") }
            FormField { id: proxyEditName; width: parent.width; label: qsTr("Name"); placeholder: qsTr("Optional display name") }
            FormField { id: proxyEditValue; objectName: "proxyEditValue"; width: parent.width; label: qsTr("Proxy"); placeholder: "socks5://host:port:user:password" }
            Text { objectName: "proxyEditWrong"; visible: proxyEditDialog.wrong; width: parent.width; wrapMode: Text.WordWrap; color: Theme.danger; font.pixelSize: 12; text: language.shown(root.bridge ? root.bridge.whyUnread(proxyEditValue.text) : "", language.current) }
            FormField { id: proxyEditLink; objectName: "proxyEditLink"; width: parent.width; label: qsTr("Link to change IP (mobile proxies)"); placeholder: "https://provider.example/change?key=..." }
            Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("Your provider gives it. It stays on this computer. A button to change the IP appears next to the proxy and in the menu of its profiles.") }
            Row {
                spacing: 10
                PrimaryButton { objectName: "proxyEditSave"
                    width: 130
                    text: qsTr("Save")
                    icon: "save"
                    enabled: root.bridge && root.bridge.canManage
                    onClicked: {
                        var value = root.bridge.readProxy(proxyEditValue.text, proxyEditDialog.valueBefore)
                        proxyEditDialog.wrong = value === ""
                        if (value === "" || !ipChangeBridge.saveLink(proxyEditDialog.valueBefore, value, proxyEditLink.text)) return
                        root.bridge.saveProxy(proxyEditPool.text, parseInt(proxyEditIndex.text), proxyEditName.text, value, proxyEditDialog.proxyId)
                        proxyEditDialog.close()
                    }
                }
                PrimaryButton { width: 120; text: qsTr("Cancel"); secondary: true; onClicked: proxyEditDialog.close() }
            }
        }
    }

    WorkspaceDialog {
        id: shareDialog
        objectName: "shareDialog"
        anchors.centerIn: Overlay.overlay
        modal: true
        width: Math.min(460, root.width - 60)
        height: 300
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: qsTr("Share pool"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { text: root.bridge && root.bridge.selectedPool ? qsTr('Pool "') + root.bridge.selectedPool + qsTr('" — share with another team by its slug.') : qsTr("Select a pool first."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap; width: parent.width }
            FormField { id: shareSlug; width: parent.width; label: qsTr("Target team slug"); placeholder: "team-slug" }
            Column {
                width: parent.width
                spacing: 4
                Text { text: qsTr("Permission"); color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold }
                PlainComboBox {
                    id: sharePermission
                    width: parent.width
                    model: ["attach", "read"]
                    currentIndex: 0
                }
            }
            Row {
                spacing: 10
                PrimaryButton { width: 120; text: qsTr("Share"); icon: "link"; enabled: root.bridge && root.bridge.selectedPool && shareSlug.text !== ""; onClicked: { root.bridge.sharePool(root.bridge.selectedPool, shareSlug.text, sharePermission.currentText); shareDialog.close() } }
                PrimaryButton { width: 100; text: qsTr("Cancel"); secondary: true; onClicked: shareDialog.close() }
            }
        }
    }

}
