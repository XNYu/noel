// Mirrors Sources/PartIDs.swift. The Swift enum is the human-readable table;
// these constants exist because Model.metal cannot import Swift. Keep the two
// files in sync when the mesh part ranges change.
constant uint catBodyFirst = 1;
constant uint catBodyLast = 15;
constant uint catFurFirst = 1;
constant uint catFurLast = 11;
constant uint catHaunch = 1;
constant uint catThigh = 2;
constant uint catFace = 3;
constant uint catLeftEar = 4;
constant uint catRightEar = 5;
constant uint catTail = 6;
constant uint catTailTip = 7;
constant uint catLeftPaw = 8;
constant uint catLeftEyelid = 9;
constant uint catRightEyelid = 10;
constant uint catRightPaw = 11;
constant uint catMouth = 13;
constant uint catTongue = 14;
constant uint catTeeth = 15;
constant uint catLegsFirst = 30;
constant uint catLegsLast = 33;
constant uint catBackPawsFirst = 34;
constant uint catBackPawsLast = 37;
constant uint catBackPawToesFirst = 36;
constant uint catBackPawToesLast = 37;
constant uint catAppendagesFirst = 30;
constant uint catAppendagesLast = 37;

constant uint ornamentsFirst = 16;
constant uint ornamentsLast = 23;
constant uint baublesFirst = 16;
constant uint baublesLast = 21;
constant uint bellsFirst = 22;
constant uint bellsLast = 23;
constant uint ornamentCount = 8;
constant uint bellOffset = 6;

constant uint baseGiftsFirst = 24;
constant uint baseGiftsLast = 28;
constant uint baseGiftCount = 5;
constant uint giftLidsFirst = 38;
constant uint giftLidsLast = 42;
constant uint giftLidOffset = 14;

constant uint parcel = 43;
constant uint dailyStocking = 44;
constant uint dailyFish = 45;
constant uint dailySnowflake = 46;
constant uint dailyItemsFirst = 44;
constant uint dailyItemsLast = 74;
constant uint dailyItemCount = 31;
constant uint dailyThreadsFirst = 75;
constant uint dailyThreadsLast = 105;
constant uint dailyThreadOffset = 31;
