/// Stable design indices are shared by the save file and the baked model.
enum GiftCatalog {
    static let countPerPerson = 15
    static let names = [
        "Red Stocking", "Golden Fish", "Snowflake", "Candy Cane", "Golden Star",
        "Blue Mitten", "Red Bow", "Gingerbread Person", "Golden Bell", "Snowman",
        "Holly Wreath", "Red Bauble", "Crescent Moon", "Heart", "Music Note",
        "Cat Paw", "Mushroom", "Acorn", "Teardrop", "Fir Tree", "Red Apple",
        "Orange Cat", "Shooting Star", "Robin", "White Rabbit", "Reindeer",
        "Love Letter", "Santa Hat", "Hot Cocoa", "Little Cabin", "Peppermint",
    ]

    /// N01–N30 in the five-column front-view atlas. The original fish is a sculpt.
    static let atlasNumbers: [Int?] = [1, nil, 12] + (2...30).filter { $0 != 12 }
}
