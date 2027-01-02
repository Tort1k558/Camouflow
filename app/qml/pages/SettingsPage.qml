import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

Flickable {
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
    id: root
    contentWidth: width
    contentHeight: Math.max(height + 1, content.implicitHeight + 80)
    clip: true
    boundsBehavior: Flickable.StopAtBounds

    Column {
        id: content
        width: parent.width - 56
        x: 28
        y: 24
        spacing: 22

        PageHeader { width: parent.width; title: qsTr("Settings"); subtitle: qsTr("Local application preferences") }
        ConfirmDialog {
            id: privacyNotice
            width: Math.min(480, root.width - 56)
            function acknowledge() {
                ask("Enable the AI assistant?", function() {}, "I understand")
            }
        }

        SettingsSection {
            width: parent.width
            height: 128
            title: qsTr("Language · Язык")
            subtitle: qsTr("Language of the program. Your scenarios do not change; log files stay in English.")
            icon: "globe"
            accent: Theme.primary
            LanguageSwitch {}
        }

        SettingsSection {
            width: parent.width
            height: startBody.implicitHeight + 96
            title: qsTr("Tasks that go on by themselves")
            subtitle: qsTr("What this computer does for repeating tasks and remote runs")
            icon: "play"
            accent: Theme.primary
            Column {
                id: startBody
                width: parent.width
                spacing: 8
                RowLayout {
                    visible: autostartBridge.available
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Open CamouFlow together with Windows"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "startWithWindows"; Accessible.name: qsTr("Open CamouFlow together with Windows"); checked: autostartBridge.enabled; onToggled: autostartBridge.setEnabled(checked) }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; visible: autostartBridge.available; text: qsTr("It opens minimized. Repeating tasks and remote runs go on after a restart of the computer.") }
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Do not let the computer fall asleep while tasks repeat"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "keepAwake"; Accessible.name: qsTr("Do not let the computer fall asleep while tasks repeat"); checked: awakeBridge.enabled; onToggled: awakeBridge.setEnabled(checked) }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("The screen may go dark as usual. A laptop with a closed lid sleeps all the same.") }
            }
        }

        SettingsSection {
            objectName: "telegramSection"
            width: parent.width
            height: telegramBody.implicitHeight + 96
            title: qsTr("News in Telegram")
            subtitle: qsTr("A message when a repeating task has a new answer or stops working")
            icon: "zap"
            accent: Theme.primary
            Column {
                id: telegramBody
                width: parent.width
                spacing: 10
                Text { visible: !telegramBridge.connected; width: parent.width; wrapMode: Text.WordWrap; color: Theme.text; font.pixelSize: 12; lineHeight: 1.35; text: qsTr("1. In Telegram open @BotFather, send /newbot, think of a name and copy the key it gives.\n2. Paste the key here and press Connect.\n3. Press Open the bot, and in it press Start. The rest is done by itself.") }
                RowLayout {
                    visible: !telegramBridge.connected
                    width: parent.width; spacing: 10
                    FormField { id: telegramKey; objectName: "telegramKey"; Layout.fillWidth: true; label: qsTr("Key of the bot"); placeholder: "123456789:AAH..." }
                    PrimaryButton { objectName: "telegramConnect"; Layout.alignment: Qt.AlignBottom; text: telegramBridge.busy ? qsTr("Checking...") : qsTr("Connect"); enabled: !telegramBridge.busy && telegramKey.text.trim() !== ""; onClicked: telegramBridge.connectBot(telegramKey.text) }
                }
                RowLayout {
                    visible: telegramBridge.connected
                    width: parent.width; spacing: 10
                    Text { objectName: "telegramName"; Layout.fillWidth: true; text: qsTr("Messages go to: ") + telegramBridge.name; textFormat: Text.PlainText; color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; elide: Text.ElideRight }
                    PrimaryButton { objectName: "telegramTest"; text: qsTr("Send a test"); secondary: true; enabled: !telegramBridge.busy; onClicked: telegramBridge.sendTest() }
                    PrimaryButton { objectName: "telegramDisconnect"; text: qsTr("Disconnect"); secondary: true; onClicked: { telegramKey.text = ""; telegramBridge.disconnectBot() } }
                }
                RowLayout {
                    visible: telegramBridge.bot !== "" && !telegramBridge.connected
                    width: parent.width; spacing: 10
                    Text { objectName: "telegramWait"; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; text: telegramBridge.busy ? qsTr("Waiting for your first word to the bot…") : qsTr("The key is right. Your bot: @") + telegramBridge.bot }
                    PrimaryButton { objectName: "telegramOpenBot"; text: telegramBridge.busy ? qsTr("Cancel") : qsTr("Open the bot"); icon: telegramBridge.busy ? "" : "globe"; secondary: telegramBridge.busy; onClicked: telegramBridge.busy ? telegramBridge.stopWaiting() : telegramBridge.openBot() }
                }
                Text { objectName: "telegramError"; visible: telegramBridge.error !== ""; width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12; text: language.shown(telegramBridge.error, language.current) }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("This is your own bot. The name of the task, the profile and the answer go from this computer to Telegram, not to us. The key stays on this computer.") }
            }
        }

        SettingsSection {
            width: parent.width
            height: sessionBody.implicitHeight + 96
            title: qsTr("Browser sessions")
            subtitle: qsTr("What a profile keeps between launches")
            icon: "globe"
            accent: Theme.primary
            Column {
                id: sessionBody
                anchors.fill: parent
                spacing: 8
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Reopen tabs when a profile starts"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox {
                        objectName: "restoreTabs"
                        checked: settingsBridge ? settingsBridge.restoreTabs : true
                        onToggled: settingsBridge.setRestoreTabs(checked)
                    }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("Cookies, including login sessions, are always kept. Scenario and AI runs use the same cookies but start with one clean tab. Unsaved form text is not restored.") }
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Type the clipboard by Ctrl+Shift+B"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "typedPaste"; checked: typedPasteBridge.enabled; onToggled: typedPasteBridge.setEnabled(checked) }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("Sites see whether a password was pasted. In the browser of a profile this shortcut types the copied text key by key, as a person does. Press it again to stop.") }
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Ask when another profile had the same IP"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "sharedIpEnabled"; checked: sharedIpBridge.enabled; onToggled: sharedIpBridge.setEnabled(checked) }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("Before a profile opens, CamouFlow looks whether sites have seen its IP from another of your profiles in the last 30 days. Profiles without a proxy are asked about once.") }
            }
        }

        SettingsSection {
            width: parent.width
            height: sitesBody.implicitHeight + 96
            title: qsTr("Sites in every profile")
            subtitle: qsTr("What a person finds in a browser at once")
            icon: "globe"
            accent: Theme.primary
            Column {
                id: sitesBody
                anchors.fill: parent
                spacing: 8
                Text { text: qsTr("Start pages"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12 }
                Rectangle {
                    radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border;
                    width: parent.width; height: 74
                    ScrollView {
                        anchors.fill: parent; anchors.margins: 4; clip: true
                        TextArea { id: commonStartPages; objectName: "commonStartPages"; text: settingsBridge ? settingsBridge.startPages : ""; color: Theme.text; placeholderText: "google.com"; placeholderTextColor: Theme.dim; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; font.pixelSize: 13; background: Item {} }
                    }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("Open with every profile that has no start pages of its own, one address in a line. A site that is already open is not opened twice; scenarios are not affected.") }
                PrimaryButton { text: qsTr("Save"); secondary: true; enabled: commonStartPages.text !== settingsBridge.startPages; onClicked: settingsBridge.setStartPages(commonStartPages.text) }
                Text { text: qsTr("Bookmarks"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12 }
                Rectangle {
                    radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border;
                    width: parent.width; height: 74
                    ScrollView {
                        anchors.fill: parent; anchors.margins: 4; clip: true
                        TextArea { id: commonBookmarks; objectName: "commonBookmarks"; text: settingsBridge ? settingsBridge.bookmarks : ""; color: Theme.text; placeholderText: qsTr("Google::google.com"); placeholderTextColor: Theme.dim; textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap; font.pixelSize: 13; background: Item {} }
                    }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("Appear on the bookmarks bar of every profile, one in a line: Name::address or only an address. A new profile of Camoufox gets them at its second start. A bookmark that you delete in a browser does not come back.") }
                PrimaryButton { objectName: "saveBookmarks"; text: qsTr("Save"); secondary: true; enabled: commonBookmarks.text !== settingsBridge.bookmarks; onClicked: settingsBridge.setBookmarks(commonBookmarks.text) }
            }
        }
        SettingsSection {
            width: parent.width
            height: updateBody.implicitHeight + 96
            title: qsTr("Updates")
            subtitle: qsTr("You have CamouFlow ") + updateBridge.currentVersion
            icon: "refresh"
            accent: Theme.primary
            Column {
                id: updateBody
                width: parent.width
                spacing: 12
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Tell me about new versions"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "automaticUpdates"; Accessible.name: qsTr("Tell me about new versions"); checked: updateBridge.automatic; onToggled: updateBridge.setAutomatic(checked) }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("The application asks GitHub for the latest version twice a day, or our site when GitHub does not open, and sends nothing about you or your profiles. Nothing is installed without your click.") }
                PrimaryButton { text: updateBridge.checking ? qsTr("Checking...") : qsTr("Check now"); secondary: true; enabled: !updateBridge.checking && !updateBridge.running; onClicked: updateBridge.check() }
            }
        }

        SettingsSection {
            objectName: "remoteSection"
            width: parent.width
            height: remoteBody.implicitHeight + 96
            title: qsTr("Remote runs")
            subtitle: qsTr("Start scenarios on this computer from the team console, on a schedule or from your scripts")
            icon: "play"
            accent: Theme.primary
            Column {
                id: remoteBody
                width: parent.width
                spacing: 12
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Accept my runs on this computer"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "remoteEnabled"; Accessible.name: qsTr("Remote runs"); enabled: remoteBridge.available; checked: remoteBridge.enabled; onToggled: remoteBridge.setEnabled(checked) }
                }
                RowLayout {
                    visible: remoteBridge.enabled
                    width: parent.width; spacing: 10
                    Column {
                        Layout.fillWidth: true; spacing: 4
                        Text { width: parent.width; text: qsTr("Send result files to the console"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        Text { width: parent.width; text: qsTr("What a run started from the console writes with \"Write file\" steps is kept on the server for 30 days, visible only to you. Up to 256 KB per run."); color: Theme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                    }
                    PlainCheckBox { objectName: "remoteFiles"; Accessible.name: qsTr("Send result files to the console"); checked: remoteBridge.sendsFiles; onToggled: remoteBridge.setSendsFiles(checked) }
                }
                Text {
                    objectName: "remoteStatus"
                    width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 11
                    color: remoteBridge.error !== "" ? Theme.danger : Theme.muted
                    text: !remoteBridge.available ? qsTr("Sign in on the Account page first: runs come from your team.")
                          : remoteBridge.error !== "" ? remoteBridge.error
                          : remoteBridge.enabled ? qsTr("Working as ") + remoteBridge.computer + qsTr(". Keep the application open. Only runs you start yourself come here, not those of your teammates.")
                          : qsTr("Only runs you start yourself will come here, not those of your teammates. The application must be open.")
                }
                PrimaryButton { visible: remoteBridge.enabled; text: qsTr("Open the console"); secondary: true; onClicked: Qt.openUrlExternally("https://camouflow.site/console") }
            }
        }

        SettingsSection {
            width: parent.width
            height: apiBody.implicitHeight + 96
            title: qsTr("AI agents and local API")
            subtitle: qsTr("For AI agents such as Claude and Cursor, and for your own scripts")
            icon: "link"
            accent: Theme.primary
            Column {
                id: apiBody
                width: parent.width
                spacing: 12
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { text: qsTr("Accept requests from programs on this computer"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                    PlainCheckBox { objectName: "apiEnabled"; Accessible.name: qsTr("Local API"); checked: apiBridge.enabled; onToggled: apiBridge.setEnabled(checked) }
                }
                RowLayout {
                    width: parent.width; spacing: 10
                    visible: apiBridge.enabled
                    FormField { id: apiPort; objectName: "apiPort"; Layout.preferredWidth: 180; label: qsTr("Port"); text: String(apiBridge.port); onEditingFinished: apiBridge.setPort(text) }
                    PrimaryButton { Layout.alignment: Qt.AlignBottom; text: qsTr("Copy key"); secondary: true; onClicked: apiBridge.copyKey() }
                    PrimaryButton { Layout.alignment: Qt.AlignBottom; text: qsTr("New key"); secondary: true; onClicked: apiKeyDialog.ask(qsTr("Replace the key? Scripts with the current key will stop working."), function() { apiBridge.newKey() }, qsTr("Replace")) }
                    PrimaryButton { objectName: "copyAgent"; Layout.alignment: Qt.AlignBottom; text: qsTr("Connect an AI agent"); onClicked: apiBridge.copyAgentSetup() }
                    PrimaryButton { Layout.alignment: Qt.AlignBottom; text: qsTr("How to use"); secondary: true; onClicked: Qt.openUrlExternally("https://github.com/Tort1k558/Camouflow/blob/main/docs/LOCAL_API.md") }
                    Item { Layout.fillWidth: true }
                }
                RowLayout {
                    visible: apiBridge.enabled
                    width: parent.width; spacing: 10
                    Column {
                        Layout.fillWidth: true; spacing: 4
                        Text { width: parent.width; text: qsTr("What AI agents may do"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        Text {
                            objectName: "agentLevelNote"
                            width: parent.width; color: Theme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap
                            text: apiBridge.agentLevel === "read" ? qsTr("Open profiles and pages and read them. Nothing is clicked, typed or started.")
                                  : apiBridge.agentLevel === "manage" ? qsTr("Everything: also create profiles, change tags and notes, and delete profiles. Deleted ones can be restored for 30 days.")
                                  : qsTr("Read pages, click, type and run your scenarios. Profiles are not created or deleted.")
                        }
                    }
                    PlainComboBox {
                        objectName: "agentLevel"
                        Layout.preferredWidth: 210
                        readonly property var levels: ["read", "act", "manage"]
                        model: ["Only read", "Work on pages", "Also manage profiles"]
                        currentIndex: levels.indexOf(apiBridge.agentLevel)
                        onActivated: function(index) { apiBridge.setAgentLevel(levels[index]) }
                        Accessible.name: qsTr("What AI agents may do")
                    }
                }
                Text {
                    objectName: "apiStatus"
                    width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 11
                    color: apiBridge.error !== "" ? Theme.danger : Theme.muted
                    text: apiBridge.error !== "" ? language.shown(apiBridge.error, language.current)
                          : apiBridge.enabled ? qsTr("Working at ") + apiBridge.address + qsTr(". Anyone with the key can control your profiles, so keep it private.")
                          : qsTr("Off. When on, an AI agent can work in your profiles, and scripts can connect Playwright or Puppeteer to CloakBrowser and Glint.")
                }
            }
            ConfirmDialog { id: apiKeyDialog }
        }

        SettingsSection {
            width: parent.width
            height: appBody.implicitHeight + 96
            title: qsTr("App Settings")
            subtitle: qsTr("Runtime configuration")
            icon: "settings"
            accent: Theme.primary
            Column {
                id: appBody
                anchors.fill: parent
                spacing: 12
                Text { text: qsTr("Data root"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12 }
                RowLayout {
                    width: parent.width; spacing: 10
                    Rectangle {
                        Layout.fillWidth: true
                        height: 42
                        radius: 11
                        color: Theme.subtle
                        border.color: Theme.border
                        Text { anchors.fill: parent; anchors.margins: 12; text: settingsBridge ? settingsBridge.dataRoot : ""; textFormat: Text.PlainText; color: Theme.muted; elide: Text.ElideMiddle; font.pixelSize: 12 }
                    }
                    PrimaryButton { objectName: "openDataRoot"; text: qsTr("Open the folder"); icon: "folder"; secondary: true; onClicked: Qt.openUrlExternally("file:///" + encodeURI(settingsBridge.dataRoot.replace(/\\/g, "/")).replace(/#/g, "%23")) }
                }
                FormField {
                    id: serverUrl
                    width: parent.width
                    label: qsTr("Server URL (changing servers requires signing in again)")
                    placeholder: "https://api.example.com"
                    text: settingsBridge ? settingsBridge.serverUrl : ""

                }
                Text {
                    objectName: "serverOpen"; width: parent.width; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12
                    visible: /^\s*http:\/\/(?!localhost\b|127\.)/i.test(serverUrl.text)
                    text: qsTr("Without https the password goes over the network in the open. Use it only inside your own network.")
                }
                PrimaryButton { text: qsTr("Save server URL"); secondary: true; onClicked: settingsBridge.saveServerUrl(serverUrl.text) }
            }
        }

        SettingsSection {
            width: parent.width
            height: aiColumn.implicitHeight + 94
            title: qsTr("AI Assistant")
            subtitle: qsTr("Does a task in the browser that you describe in words")
            icon: "settings"
            accent: Theme.primary
            Column {
                id: aiColumn
                property bool manual: false
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                spacing: 12

                RowLayout {
                    width: parent.width; spacing: 10
                    Text {
                        objectName: "aiState"
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 13; font.weight: Font.DemiBold
                        color: aiBridge.configured ? Theme.success : Theme.text
                        text: aiBridge.configured ? qsTr("Connected. Model: ") + settingsBridge.aiModel : qsTr("Not connected")
                    }
                    PrimaryButton { objectName: "aiSettingsConnect"; text: aiBridge.configured ? qsTr("Connect another one") : qsTr("Connect AI"); icon: "zap"; secondary: aiBridge.configured; onClicked: aiConnect.openNew() }
                    PrimaryButton { objectName: "aiManual"; text: aiColumn.manual ? qsTr("Hide the fields") : qsTr("Set up by hand"); secondary: true; onClicked: aiColumn.manual = !aiColumn.manual }
                }
                AIConnectDialog { id: aiConnect }
                Text {
                    width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11
                    text: qsTr("Privacy: while running a task, the structure of the visited pages (page text, URLs and labels; editable document contents are excluded) is sent to the provider you configure. Run a local Ollama endpoint to keep everything on this machine.")
                }
                Column {
                    width: parent.width; spacing: 12
                    visible: aiColumn.manual
                    RowLayout {
                        width: parent.width; spacing: 10
                        Text { text: qsTr("Enable AI assistant"); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                        PlainCheckBox {
                            id: aiEnabled
                            checked: settingsBridge ? settingsBridge.aiEnabled : false
                            onCheckedChanged: { if (checked && !(settingsBridge && settingsBridge.aiEnabled)) privacyNotice.acknowledge() }
                        }
                    }
                    FormField { id: aiBaseUrl; width: parent.width; label: qsTr("Base URL (OpenAI-compatible, e.g. https://api.z.ai/api/paas/v4)"); placeholder: "http://localhost:11434/v1"; text: settingsBridge ? settingsBridge.aiBaseUrl : "" }
                    FormField { id: aiApiKey; width: parent.width; label: qsTr("API key (stored locally, like server tokens)"); placeholder: "sk-…"; echoMode: TextInput.Password; text: settingsBridge ? settingsBridge.aiApiKey : "" }
                    RowLayout {
                        width: parent.width; spacing: 10
                        FormField { id: aiModel; Layout.fillWidth: true; label: qsTr("Model"); placeholder: "glm-4.7"; text: settingsBridge ? settingsBridge.aiModel : "" }
                        FormField { id: aiMaxSteps; Layout.preferredWidth: 120; label: qsTr("Max steps"); text: settingsBridge ? settingsBridge.aiMaxSteps : "25" }
                    }
                    RowLayout {
                        width: parent.width; spacing: 10
                        PrimaryButton { text: qsTr("Save AI settings"); secondary: true; onClicked: settingsBridge.saveAiSettings(aiEnabled.checked, aiBaseUrl.text, aiApiKey.text, aiModel.text, aiMaxSteps.text) }
                        PrimaryButton { text: qsTr("Test connection"); secondary: true; onClicked: settingsBridge.testAiDraft(aiBaseUrl.text, aiApiKey.text, aiModel.text) }
                    }
                }
                RowLayout {
                    width: parent.width; spacing: 10
                    Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: qsTr("When a site has changed, ask AI where the button is now"); color: Theme.text; font.pixelSize: 12 }
                    PlainCheckBox {
                        objectName: "aiSelectorRepairEnabled"
                        checked: settingsBridge ? settingsBridge.aiSelectorRepairEnabled : false
                        onToggled: settingsBridge.setAiSelectorRepairEnabled(checked)
                    }
                }
                Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 11; text: qsTr("After a failed run AI looks for the lost button or field and proposes a correction. Names of the elements of the page go to your provider, two requests at most. Nothing changes until you agree on the page Runs.") }
            }
        }
    }
}
