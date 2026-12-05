// SPDX-License-Identifier: GPL-2.0-or-later
//
// Trophy list viewer for a nativeps5 title. Reads the list_<user>_<service>.json the running title publishes and
// refreshes while the game runs. Locked trophies do not show their names (see TrophyModel).
//   NPS5Trophies <list.json | folder>    a folder is searched for the newest list_*.json
import AppKit
import SwiftUI
import TrophyModel

@MainActor
final class Store: ObservableObject {
    @Published var list: TrophyList?
    @Published var message = "Waiting for a trophy list. Start the title once; it writes the list as soon as it loads."
    let root: URL
    private var file: URL?
    private var stamp: Date?
    private var timer: Timer?

    init(root: URL) {
        self.root = root
        reload()
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.reload() }
        }
    }

    func iconURL(_ relative: String?) -> URL? {
        guard let relative, let file else { return nil }
        return file.deletingLastPathComponent().appendingPathComponent(relative)
    }

    private func reload() {
        guard let found = TrophyList.newestList(at: root) else { return }
        let date = (try? found.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? nil
        if found == file, date == stamp { return }
        do {
            let loaded = try TrophyList.load(from: found)
            file = found
            stamp = date
            if loaded != list { list = loaded }
        } catch {
            message = "Could not read \(found.lastPathComponent): \(error)"
        }
    }
}

enum Filter: String, CaseIterable, Identifiable {
    case all = "All", earned = "Earned", locked = "Locked"
    var id: String { rawValue }
}

extension Grade {
    var color: Color {
        switch self {
        case .platinum: return Color(red: 0.62, green: 0.80, blue: 0.95)
        case .gold: return Color(red: 0.96, green: 0.76, blue: 0.20)
        case .silver: return Color(red: 0.72, green: 0.74, blue: 0.78)
        case .bronze: return Color(red: 0.80, green: 0.50, blue: 0.28)
        }
    }
}

struct GradeBadge: View {
    let grade: Grade
    var dimmed = false
    var body: some View {
        Image(systemName: "trophy.fill")
            .font(.system(size: 13, weight: .semibold))
            .foregroundStyle(dimmed ? Color.secondary.opacity(0.5) : grade.color)
            .help(grade.label)
    }
}

struct TrophyIcon: View {
    let trophy: Trophy
    @EnvironmentObject var store: Store
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 10, style: .continuous).fill(.quaternary)
            if let url = store.iconURL(trophy.displayIcon), let image = NSImage(contentsOf: url) {
                Image(nsImage: image).resizable().scaledToFill()
            } else {
                Image(systemName: trophy.unlocked ? "trophy.fill" : (trophy.hidden ? "questionmark" : "lock.fill"))
                    .font(.system(size: 22, weight: .medium))
                    .foregroundStyle(.secondary)
            }
        }
        .frame(width: 56, height: 56)
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(trophy.unlocked ? trophy.grade.color : .clear, lineWidth: 2))
    }
}

struct TrophyRow: View {
    let trophy: Trophy
    let revealed: Bool
    let toggleReveal: () -> Void
    var body: some View {
        HStack(spacing: 14) {
            TrophyIcon(trophy: trophy)
            VStack(alignment: .leading, spacing: 3) {
                Text(trophy.displayName)
                    .font(.headline)
                    .foregroundStyle(trophy.unlocked ? .primary : .secondary)
                HStack(spacing: 6) {
                    Text(trophy.displayDescription(revealed: revealed))
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .italic(trophy.canReveal && !revealed)
                        .fixedSize(horizontal: false, vertical: true)
                    if trophy.canReveal {
                        Button(action: toggleReveal) {
                            Image(systemName: revealed ? "eye.slash" : "eye")
                        }
                        .buttonStyle(.borderless)
                        .help(revealed ? "Hide the description" : "Reveal the description")
                    }
                }
                if let fraction = trophy.fraction {
                    HStack(spacing: 8) {
                        ProgressView(value: fraction).tint(trophy.grade.color)
                        Text("\(trophy.progress ?? 0)/\(trophy.target ?? 0)")
                            .font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: 260)
                }
            }
            Spacer(minLength: 12)
            VStack(alignment: .trailing, spacing: 4) {
                GradeBadge(grade: trophy.grade, dimmed: !trophy.unlocked)
                if trophy.unlocked, let at = trophy.unlockedAt {
                    Text(Date(timeIntervalSince1970: TimeInterval(at)), format: .dateTime.day().month(.abbreviated).year().hour().minute())
                        .font(.caption).foregroundStyle(.secondary)
                } else if trophy.unlocked {
                    Text("Earned").font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .padding(.vertical, 6)
        .opacity(trophy.unlocked ? 1 : 0.85)
    }
}

struct Header: View {
    let list: TrophyList
    var body: some View {
        HStack(spacing: 22) {
            ZStack {
                Circle().stroke(.quaternary, lineWidth: 8)
                Circle().trim(from: 0, to: Double(list.percent) / 100)
                    .stroke(Grade.platinum.color, style: StrokeStyle(lineWidth: 8, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                VStack(spacing: 0) {
                    Text("\(list.percent)%").font(.title2.bold().monospacedDigit())
                    Text("\(list.earned)/\(list.total)").font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                }
            }
            .frame(width: 84, height: 84)
            VStack(alignment: .leading, spacing: 8) {
                Text(list.title).font(.title2.bold())
                HStack(spacing: 18) {
                    ForEach(Grade.allCases, id: \.self) { grade in
                        HStack(spacing: 5) {
                            GradeBadge(grade: grade)
                            Text("\(list.count(grade, earnedOnly: true))/\(list.count(grade))")
                                .font(.callout.monospacedDigit())
                        }
                    }
                }
            }
            Spacer()
        }
        .padding(18)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }
}

struct ContentView: View {
    @EnvironmentObject var store: Store
    @State private var filter = Filter.all
    @State private var revealed = Set<Int>()
    @State private var revealAll = false

    var body: some View {
        Group {
            if let list = store.list {
                VStack(spacing: 14) {
                    Header(list: list)
                    Picker("", selection: $filter) {
                        ForEach(Filter.allCases) { Text($0.rawValue).tag($0) }
                    }
                    .pickerStyle(.segmented).labelsHidden().frame(maxWidth: 320)
                    Toggle("Reveal", isOn: $revealAll)
                        .toggleStyle(.switch).controlSize(.small)
                    List(rows(list)) { trophy in
                        TrophyRow(trophy: trophy, revealed: revealAll || revealed.contains(trophy.id)) {
                            if revealed.contains(trophy.id) { revealed.remove(trophy.id) } else { revealed.insert(trophy.id) }
                            if revealAll { revealAll = false; revealed = Set(list.trophies.map(\.id)).subtracting([trophy.id]) }
                        }
                    }
                        .listStyle(.inset)
                }
                .padding(16)
            } else {
                ContentUnavailableView("No trophies yet", systemImage: "trophy", description: Text(store.message))
            }
        }
        .frame(minWidth: 520, minHeight: 560)
    }

    // Earned first (newest on top), then the locked ones in the game's own order.
    private func rows(_ list: TrophyList) -> [Trophy] {
        let all = list.trophies.filter {
            switch filter {
            case .all: return true
            case .earned: return $0.unlocked
            case .locked: return !$0.unlocked
            }
        }
        let earned = all.filter(\.unlocked).sorted { ($0.unlockedAt ?? 0) > ($1.unlockedAt ?? 0) }
        return earned + all.filter { !$0.unlocked }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

@main
struct TrophiesApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var store: Store

    init() {
        let args = CommandLine.arguments.dropFirst()
        let path = args.first ?? FileManager.default.currentDirectoryPath
        _store = StateObject(wrappedValue: Store(root: URL(fileURLWithPath: path)))
    }

    var body: some Scene {
        WindowGroup("Trophies") {
            ContentView().environmentObject(store)
        }
        .windowResizability(.contentMinSize)
    }
}
