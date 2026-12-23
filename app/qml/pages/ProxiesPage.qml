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
                Layout.fillWidth: true; height: 64; title: "Proxies"
                subtitle: !root.bridge || !root.bridge.hasProxies ? "Add proxies here, then assign them in profile settings"
                          : root.bridge.active + " working" + (root.bridge.failed > 0 ? ", " + root.bridge.failed + " failed" : "") + (root.bridge.unchecked > 0 ? ", " + root.bridge.unchecked + " not checked" : "") + (root.bridge.checking > 0 ? ", checking " + root.bridge.checking : "")
            }
            PrimaryButton { objectName: "checkAllProxies"; text: root.bridge && root.bridge.checking > 0 ? "Checking..." : "Check all"; icon: "refresh"; secondary: true; visible: root.bridge && root.bridge.hasProxies; enabled: root.bridge && root.bridge.canRun && root.bridge.checking === 0; onClicked: root.bridge.checkAll() }
            PrimaryButton { objectName: "importProxies"; text: "Add proxies"; icon: "plus"; enabled: root.bridge && root.bridge.canManage; onClicked: proxyImportDialog.open() }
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
                    Text { text: "Need proxies?"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Text { Layout.fillWidth: true; text: "Partner links. CamouFlow may earn a commission. Links open in your browser."; color: Theme.dim; font.pixelSize: 11; elide: Text.ElideRight }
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
                placeholder: "Search name, address or location"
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
            PrimaryButton { text: "Reset"; secondary: true; visible: root.filtersActive; onClicked: root.bridge.setProxyFilters("", "") }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: 34
                orientation: ListView.Horizontal; spacing: 6; clip: true
                model: root.bridge ? root.bridge.poolsModel : null
                delegate: Chip {
                    label: model.name === "All pools" ? "All groups" : model.name
                    count: model.total
                    badge: model.source === "shared" ? "shared" : model.source === "global" ? "global" : ""
                    selected: model.selected
                    onClicked: if (root.bridge) root.bridge.selectPool(model.name)
                }
            }
            PrimaryButton { text: "Group"; secondary: true; onClicked: groupMenu.popup() }
        }
        Rectangle {
            objectName: "proxySelectionBar"
            visible: root.bridge && root.bridge.selectedCount > 0
            Layout.fillWidth: true; Layout.preferredHeight: 42
            radius: Theme.radiusSm; color: Theme.sidebar
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 5; spacing: 6
                Text { Layout.fillWidth: true; text: (root.bridge ? root.bridge.selectedCount : 0) + " selected"; color: Theme.sidebarText; font.pixelSize: 13; font.weight: Font.DemiBold }
                PrimaryButton { Layout.preferredHeight: 32; text: "Unassign from profiles"; secondary: true; enabled: root.bridge && root.bridge.canManage; onClicked: root.bridge.releaseSelected() }
                PrimaryButton { objectName: "quarantineRelease"; Layout.preferredHeight: 32; text: "Remove quarantine"; secondary: true; visible: root.bridge && root.bridge.canReleaseQuarantine; enabled: visible; onClicked: root.bridge.releaseQuarantineSelected() }
                PrimaryButton { Layout.preferredHeight: 32; text: "Delete"; danger: true; enabled: root.bridge && root.bridge.canAdmin; onClicked: confirmDialog.ask("Delete the selected proxies? This action cannot be undone.", function() { root.bridge.removeSelected() }) }
                PrimaryButton { Layout.preferredHeight: 32; text: "Clear"; secondary: true; onClicked: root.bridge.clearSelection() }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: Theme.radius; color: Theme.card; border.color: Theme.border; clip: true
            Item {
                id: header
                x: 1; y: 1; width: parent.width - 2; height: 38
                visible: proxyList.count > 0
                readonly property bool wide: width >= 980
                component Heading: Text { color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 14
                    Item { Layout.preferredWidth: 30 }
                    Heading { Layout.preferredWidth: 190; text: "Name" }
                    Heading { Layout.fillWidth: true; Layout.minimumWidth: 130; text: "Address" }
                    Heading { visible: header.wide; Layout.preferredWidth: 160; text: "Location" }
                    Heading { Layout.preferredWidth: 60; text: "Speed"; horizontalAlignment: Text.AlignRight }
                    Heading { Layout.preferredWidth: header.wide ? 210 : 150; text: "Status" }
                    Heading { Layout.preferredWidth: 152; text: proxyList.count + (proxyList.count === 1 ? " proxy" : " proxies"); horizontalAlignment: Text.AlignRight }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
            }
            ListView {
                id: proxyList
                objectName: "proxyList"
                x: 1; y: header.visible ? 39 : 1; width: parent.width - 2; height: parent.height - y - 1
                BusyIndicator { anchors.centerIn: parent; running: root.bridge && root.bridge.loading && proxyList.count === 0; visible: running }
                EmptyState { anchors.centerIn: parent; width: Math.min(400, parent.width); visible: proxyList.count === 0 && root.bridge && !root.bridge.loading; title: root.filtersActive ? "No matching proxies" : "No proxies yet"; description: root.filtersActive ? "Change the search or reset filters." : "Press Add proxies and paste the list from your provider."; icon: "network" }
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
                    accent: model.accent
                    selected: model.selected
                    canRun: root.bridge.canRun
                    canManage: root.bridge.canManage
                    canAdmin: root.bridge.canAdmin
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
                        confirmDialog.ask("Delete this proxy? This action cannot be undone.", function() { root.bridge.deleteProxy(pool, index, proxyId) })
                    }
                }
            }
        }
    }
    Menu {
        id: groupMenu
        MenuItem { text: "New group"; enabled: root.bridge && root.bridge.canManage; onTriggered: { poolNameInput.text = ""; poolDialog.mode = "new"; poolDialog.open() } }
        MenuSeparator {}
        MenuItem { text: "Share with another team"; enabled: root.bridge && root.bridge.selectedPool && root.bridge.canManage; onTriggered: { shareSlug.text = ""; shareDialog.open() } }
        MenuItem { text: "Rename group"; enabled: root.bridge && root.bridge.selectedPool && root.bridge.canManage; onTriggered: { poolNameInput.text = root.bridge.selectedPool; poolDialog.mode = "rename"; poolDialog.open() } }
        MenuSeparator {}
        MenuItem { text: "Delete group"; enabled: root.bridge && root.bridge.selectedPool && root.bridge.canAdmin; onTriggered: confirmDialog.ask('Delete group "' + root.bridge.selectedPool + '" and its proxies?', function() { root.bridge.deleteSelectedPool() }) }
    }
    WorkspaceDialog {
        id: proxyImportDialog
        objectName: "proxyImportDialog"
        anchors.centerIn: Overlay.overlay
        width: Math.min(640, root.width - 48); height: 440; padding: 0
        background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: ColumnLayout {
            anchors.fill: parent; anchors.margins: 22; spacing: 12
            Text { text: "Add proxies"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12
                text: "One per line, in the format your provider gives. Without a scheme, SOCKS5 is assumed; for HTTP proxies add http:// in front. They go to " + (root.bridge && root.bridge.selectedPool ? "the group \"" + root.bridge.selectedPool + "\"." : "the Default group.") }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                ScrollView {
                    anchors.fill: parent; anchors.margins: 10; clip: true
                    TextArea { id: proxyInput; objectName: "proxyInput"; color: Theme.text; placeholderText: "203.0.113.10:1080:user:password\nhttp://user:password@203.0.113.11:8080"; placeholderTextColor: Theme.dim; background: Item {} font.family: Theme.monoFamily; font.pixelSize: 12 }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Item { Layout.fillWidth: true }
                PrimaryButton { text: "Cancel"; secondary: true; onClicked: proxyImportDialog.close() }
                PrimaryButton { objectName: "confirmImport"; text: "Add and check"; enabled: root.bridge && root.bridge.canManage && proxyInput.text.trim() !== ""; onClicked: { root.bridge.addProxies(proxyInput.text); proxyInput.text = ""; proxyImportDialog.close(); root.bridge.checkUnchecked() } }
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
            Text { text: poolDialog.mode === "rename" ? "Rename proxy group" : "New proxy group"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: poolNameInput; width: parent.width; label: "Group name"; placeholder: "US residential" }
            Row { spacing: 10
                PrimaryButton { width: 120; text: "Save"; icon: "save"; enabled: root.bridge && root.bridge.canManage; onClicked: { if (root.bridge) { if (poolDialog.mode === "rename") root.bridge.renameSelectedPool(poolNameInput.text); else root.bridge.createPool(poolNameInput.text) } poolDialog.close() } }
                PrimaryButton { width: 120; text: "Cancel"; secondary: true; onClicked: poolDialog.close() }
            }
        }
    }

    WorkspaceDialog {
        id: proxyEditDialog
        property string proxyId: ""
        objectName: "proxyEditDialog"
        modal: true
        width: 560
        height: 330
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: 18; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: "Proxy Settings"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            FormField { id: proxyEditPool; visible: false; width: parent.width; label: "Pool" }
            FormField { id: proxyEditIndex; visible: false; width: parent.width; label: "Index" }
            FormField { id: proxyEditName; width: parent.width; label: "Name"; placeholder: "Optional display name" }
            FormField { id: proxyEditValue; width: parent.width; label: "Proxy"; placeholder: "socks5://host:port:user:password" }
            Row {
                spacing: 10
                PrimaryButton {
                    width: 130
                    text: "Save"
                    icon: "save"
                    enabled: root.bridge && root.bridge.canManage
                    onClicked: {
                        if (root.bridge) root.bridge.saveProxy(proxyEditPool.text, parseInt(proxyEditIndex.text), proxyEditName.text, proxyEditValue.text, proxyEditDialog.proxyId)
                        proxyEditDialog.close()
                    }
                }
                PrimaryButton { width: 120; text: "Cancel"; secondary: true; onClicked: proxyEditDialog.close() }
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
            Text { text: "Share pool"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { text: root.bridge && root.bridge.selectedPool ? 'Pool "' + root.bridge.selectedPool + '" — share with another team by its slug.' : "Select a pool first."; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap; width: parent.width }
            FormField { id: shareSlug; width: parent.width; label: "Target team slug"; placeholder: "team-slug" }
            Column {
                width: parent.width
                spacing: 4
                Text { text: "Permission"; color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold }
                PlainComboBox {
                    id: sharePermission
                    width: parent.width
                    model: ["attach", "read"]
                    currentIndex: 0
                }
            }
            Row {
                spacing: 10
                PrimaryButton { width: 120; text: "Share"; icon: "link"; enabled: root.bridge && root.bridge.selectedPool && shareSlug.text !== ""; onClicked: { root.bridge.sharePool(root.bridge.selectedPool, shareSlug.text, sharePermission.currentText); shareDialog.close() } }
                PrimaryButton { width: 100; text: "Cancel"; secondary: true; onClicked: shareDialog.close() }
            }
        }
    }

}
