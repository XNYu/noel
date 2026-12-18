import Foundation

/// Stable part IDs stored in the `point.w >> 5` channel of `Art/Noel.mesh`
/// and read back from the GPU hit map.
///
/// Keep in sync with `Tools/sculpt.py`, `Tools/presents.py`, `Tools/daily.py`
/// and `Sources/Model.metal`. Swift callers should use these names instead of
/// literals; other Swift files and the Metal shaders should mirror this table.
enum PartIDs {
    // MARK: Cat (kitten body parts)

    /// Kitten body, face, ears, tail, paws and expression parts.
    static let catBody: ClosedRange<Int> = 1...15
    static let catHaunch = 1
    static let catThigh = 2
    static let catFace = 3
    static let catLeftEar = 4
    static let catRightEar = 5
    static let catTail = 6
    static let catTailTip = 7
    static let catLeftPaw = 8
    static let catLeftEyelid = 9
    static let catRightEyelid = 10
    static let catRightPaw = 11
    // 12 is unassigned.
    static let catMouth = 13
    static let catTongue = 14
    static let catTeeth = 15

    /// Skinned shadow-casting legs; each maps to the leg at the same offset.
    static let catLegs: ClosedRange<Int> = 30...33
    /// Back paw pads and toe beans.
    static let catBackPaws: ClosedRange<Int> = 34...37
    /// Everything from the cat that is not in `catBody`.
    static let catAppendages: ClosedRange<Int> = 30...37
    /// Fur-bearing body parts that receive the painted coat treatment.
    static let catFur: ClosedRange<Int> = 1...11
    /// Back paw parts that use the dark-velvet coat on a black cat.
    static let catBackPawToes: ClosedRange<Int> = 36...37

    // MARK: Hanging ornaments

    /// Six glass baubles followed by two brass bells, in `OrnamentMotion` order.
    static let ornaments: ClosedRange<Int> = 16...23
    static let baubles: ClosedRange<Int> = 16...21
    static let bells: ClosedRange<Int> = 22...23
    static let ornamentCount = 8
    /// Index of the first bell within `ornaments` (`OrnamentMotion` index).
    static let bellOffset = 6

    // MARK: Wrapped gifts on the floor

    /// Five small wrapped boxes, left to right.
    static let baseGifts: ClosedRange<Int> = 24...28
    static let baseGiftCount = 5
    /// Removable lids (with bows) for the five base gifts, one per box.
    static let giftLids: ClosedRange<Int> = 38...42
    /// `giftLids.lowerBound - baseGifts.lowerBound`; Model.metal subtracts
    /// this to map a lid back to its box.
    static let giftLidOffset = 14

    // MARK: Daily parcel and keepsakes

    /// Today's sealed parcel.
    static let parcel = 43
    /// Catalogue meshes, starting with the three original keepsakes.
    static let dailyStocking = 44
    static let dailyFish = 45
    static let dailySnowflake = 46
    static let dailyItems: ClosedRange<Int> = 44...74
    static let dailyItemCount = 31
    /// Hanging thread for each daily keepsake, in the same order as `dailyItems`.
    static let dailyThreads: ClosedRange<Int> = 75...105
    /// `dailyThreads.lowerBound - dailyItems.lowerBound`; Model.metal subtracts
    /// this from a thread part to reach its keepsake.
    static let dailyThreadOffset = 31

    // MARK: Lookup helpers

    static func isCat(_ part: Int) -> Bool {
        catBody.contains(part) || catAppendages.contains(part)
    }

    static func isBaseGift(_ part: Int) -> Bool {
        baseGifts.contains(part)
    }

    static func isGiftBox(_ part: Int) -> Bool {
        part == parcel || baseGifts.contains(part) || giftLids.contains(part)
    }

    /// Gift slot `0..<baseGiftCount` for a base gift part, or nil for other parts.
    static func baseGiftIndex(_ part: Int) -> Int? {
        isBaseGift(part) ? part - baseGifts.lowerBound : nil
    }

    static func isOrnament(_ part: Int) -> Bool {
        ornaments.contains(part)
    }

    /// `OrnamentMotion` swing index `0..<ornamentCount`, or nil for other parts.
    static func ornamentIndex(_ part: Int) -> Int? {
        isOrnament(part) ? part - ornaments.lowerBound : nil
    }

    static func isDailyItem(_ part: Int) -> Bool {
        dailyItems.contains(part)
    }

    /// Daily slot `0..<dailyItemCount` for a keepsake part, or nil for other parts.
    static func dailyItemIndex(_ part: Int) -> Int? {
        isDailyItem(part) ? part - dailyItems.lowerBound : nil
    }

    /// Part ID of the keepsake in a daily slot (`0` stocking, `1` fish, `2` snowflake).
    static func dailyItemPart(_ item: Int) -> Int {
        dailyItems.lowerBound + item
    }

    static func isDailyThread(_ part: Int) -> Bool {
        dailyThreads.contains(part)
    }
}
