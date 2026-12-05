// SPDX-License-Identifier: GPL-2.0-or-later
//
// The trophy list a running title publishes (Kyty libs/libTrophy.cpp, PublishTrophyList): list_<user>_<service>.json
// next to the unlock file, with the trophy icons in icons_<service>/. This file is the only interface; the viewer never
// reads the game image. What a locked trophy may show is decided here, not in the views.
import Foundation

public enum Grade: Int, Codable, CaseIterable, Sendable {
    case platinum = 1, gold, silver, bronze

    public var label: String {
        switch self {
        case .platinum: return "Platinum"
        case .gold: return "Gold"
        case .silver: return "Silver"
        case .bronze: return "Bronze"
        }
    }
}

public struct Trophy: Codable, Identifiable, Equatable, Sendable {
    public let id: Int
    public let groupId: Int
    public let gradeValue: Int
    public let hidden: Bool
    public let name: String
    public let description: String
    public let unlocked: Bool
    public let progressive: Bool
    public let target: Int?
    public let progress: Int?
    public let unlockedAt: Int64?
    public let icon: String?

    enum CodingKeys: String, CodingKey {
        case id, groupId, hidden, name, description, unlocked, progressive, target, progress, unlockedAt, icon
        case gradeValue = "grade"
    }

    public var grade: Grade { Grade(rawValue: gradeValue) ?? .bronze }

    // MARK: what is shown

    public static let lockedName = "Locked Trophy"
    public static let hiddenName = "Hidden Trophy"
    /// A locked trophy never shows its name; an unlocked one always does.
    public var displayName: String {
        if unlocked { return name }
        return hidden ? Trophy.hiddenName : Trophy.lockedName
    }

    public static let concealedDescription = "Description hidden"

    /// A locked trophy's description is hidden unless the player chose to reveal it; an unlocked one always shows.
    public func displayDescription(revealed: Bool = false) -> String {
        (unlocked || revealed) ? description : Trophy.concealedDescription
    }

    /// Whether a reveal control makes sense: only a locked trophy has anything to reveal.
    public var canReveal: Bool { !unlocked }

    /// The real icon only once earned; it can give the trophy away.
    public var displayIcon: String? { unlocked ? icon : nil }

    public var fraction: Double? {
        guard progressive, let target, target > 0 else { return nil }
        return min(1, Double(progress ?? 0) / Double(target))
    }
}

public struct TrophyGroup: Codable, Equatable, Sendable {
    public let id: Int
    public let name: String
}

public struct TrophyList: Codable, Equatable, Sendable {
    public let version: Int
    public let titleId: String
    public let title: String
    public let user: Int
    public let service: Int
    public let updated: Int64
    public let total: Int
    public let earned: Int
    public let percent: Int
    public let groups: [TrophyGroup]
    public let trophies: [Trophy]

    public func count(_ grade: Grade, earnedOnly: Bool = false) -> Int {
        trophies.filter { $0.grade == grade && (!earnedOnly || $0.unlocked) }.count
    }
}

public enum TrophyListError: Error, Equatable {
    case unreadable(String)
    case unsupportedVersion(Int)
}

extension TrophyList {
    public static func load(from url: URL) throws -> TrophyList {
        let data: Data
        do { data = try Data(contentsOf: url) } catch { throw TrophyListError.unreadable(url.path) }
        return try decode(data)
    }

    public static func decode(_ data: Data) throws -> TrophyList {
        let list = try JSONDecoder().decode(TrophyList.self, from: data)
        guard list.version == 1 else { throw TrophyListError.unsupportedVersion(list.version) }
        return list
    }

    /// The newest list_*.json at `url` (a file) or under it (a folder, searched recursively).
    public static func newestList(at url: URL) -> URL? {
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else { return nil }
        if !isDir.boolValue { return url }
        guard let walker = FileManager.default.enumerator(
            at: url, includingPropertiesForKeys: [.contentModificationDateKey], options: [.skipsHiddenFiles])
        else { return nil }
        var best: (URL, Date)?
        for case let file as URL in walker {
            let name = file.lastPathComponent
            guard name.hasPrefix("list_"), name.hasSuffix(".json") else { continue }
            let date = (try? file.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
            if best == nil || date > best!.1 { best = (file, date) }
        }
        return best?.0
    }
}
