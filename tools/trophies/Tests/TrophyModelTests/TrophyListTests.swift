// SPDX-License-Identifier: GPL-2.0-or-later
import XCTest
@testable import TrophyModel

final class TrophyListTests: XCTestCase {
    static let json = """
    {"version":1,"titleId":"PPSA00000","title":"Example","user":1,"service":0,"updated":1700000000,
     "total":4,"earned":1,"percent":25,"groups":[{"id":0,"name":"Base"}],
     "trophies":[
      {"id":0,"groupId":0,"grade":1,"hidden":false,"name":"All Done","description":"Get them all","unlocked":false,"progressive":false,"icon":"icons_0/0.png"},
      {"id":1,"groupId":0,"grade":4,"hidden":false,"name":"First Steps","description":"Take a step","unlocked":true,"progressive":false,"unlockedAt":1700000100,"icon":"icons_0/1.png"},
      {"id":2,"groupId":0,"grade":3,"hidden":true,"name":"Secret Name","description":"Secret text","unlocked":false,"progressive":false,"icon":"icons_0/2.png"},
      {"id":3,"groupId":0,"grade":2,"hidden":false,"name":"Collector","description":"Collect 10","unlocked":false,"progressive":true,"target":10,"progress":4}]}
    """

    func list() throws -> TrophyList { try TrophyList.decode(Data(Self.json.utf8)) }

    func testLockedTrophyNeverShowsItsName() throws {
        let l = try list()
        for t in l.trophies where !t.unlocked {
            XCTAssertNotEqual(t.displayName, t.name)
            XCTAssertNil(t.displayIcon)
            XCTAssertFalse(t.displayName.contains(t.name))
        }
    }

    func testLockedDescriptionIsHiddenByDefault() throws {
        for t in try list().trophies where !t.unlocked {
            XCTAssertEqual(t.displayDescription(), Trophy.concealedDescription)
            XCTAssertTrue(t.canReveal)
        }
    }

    func testRevealShowsDescriptionButStillNotTheName() throws {
        let l = try list()
        XCTAssertEqual(l.trophies[0].displayDescription(revealed: true), "Get them all")
        XCTAssertEqual(l.trophies[2].displayDescription(revealed: true), "Secret text")  // hidden trophy too
        XCTAssertEqual(l.trophies[2].displayName, Trophy.hiddenName)
        XCTAssertEqual(l.trophies[0].displayName, Trophy.lockedName)
    }

    func testUnlockedShowsEverything() throws {
        let t = try list().trophies[1]
        XCTAssertEqual(t.displayName, "First Steps")
        XCTAssertEqual(t.displayDescription(), "Take a step")
        XCTAssertFalse(t.canReveal)
        XCTAssertEqual(t.displayIcon, "icons_0/1.png")
        XCTAssertEqual(t.unlockedAt, 1700000100)
    }

    func testProgressFractionAndCounts() throws {
        let l = try list()
        XCTAssertEqual(l.trophies[3].fraction, 0.4)
        XCTAssertNil(l.trophies[0].fraction)
        XCTAssertEqual(l.count(.bronze, earnedOnly: true), 1)
        XCTAssertEqual(l.count(.gold, earnedOnly: true), 0)
        XCTAssertEqual(l.count(.platinum), 1)
    }

    func testUnsupportedVersionIsRefused() {
        let bad = Self.json.replacingOccurrences(of: "\"version\":1", with: "\"version\":2")
        XCTAssertThrowsError(try TrophyList.decode(Data(bad.utf8)))
    }
}
