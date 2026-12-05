// swift-tools-version:6.0
import PackageDescription

let package = Package(
    name: "NPS5Trophies",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "TrophyModel", path: "Sources/TrophyModel"),
        .executableTarget(name: "NPS5Trophies", dependencies: ["TrophyModel"], path: "Sources/NPS5Trophies"),
        .testTarget(name: "TrophyModelTests", dependencies: ["TrophyModel"], path: "Tests/TrophyModelTests"),
    ]
)
