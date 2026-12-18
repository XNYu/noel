ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
APP := $(ROOT)/Xmas.app
CONTENTS := $(APP)/Contents
BLENDER ?= /Applications/Blender.app/Contents/MacOS/Blender
PY := uv run --no-project -p 3.12 --with-requirements "$(ROOT)/Tools/requirements.txt" python
SWIFT := $(wildcard $(ROOT)/Sources/*.swift)
METAL ?= xcrun -sdk macosx metal
METALLIB ?= xcrun -sdk macosx metallib
MODEL_LIB := $(ROOT)/build/Model.metallib
PREBUILT_MODEL_LIB := $(ROOT)/Art/Model.metallib
METAL_CACHE := $(ROOT)/build/metal-module-cache
# Model.metal and every shader it includes; FelineStudy.metal is compiled at
# runtime by its own study workflow and must not trigger a metallib rebuild.
SHADER_DEPS := $(filter-out $(ROOT)/Sources/FelineStudy.metal,$(wildcard $(ROOT)/Sources/*.metal)) $(ROOT)/Art/CatBind.metal
CONTACT_DEPS := $(ROOT)/Tools/CatContacts.metal $(SHADER_DEPS)
# Runtime resources: raw Metal sources are no longer shipped; FelineStudy.metal
# stays because Sources/FelineStudy.swift still compiles it for --skeleton-proof.
ASSETS := $(addprefix $(ROOT)/Art/,Tree.png Xmas.icns Bulbs.plist Noel.wav Noel.mesh AssetKit/Noel-Front.png) $(ROOT)/Sources/FelineStudy.metal
RENDER := $(addprefix $(ROOT)/Sources/,ToonRenderer.swift PawsRenderer.swift BranchSites.swift Coat.swift CatMotion.swift CatRig.swift OrnamentMotion.swift DragMotion.swift PartIDs.swift SnowSites.swift AmbientEffects.swift)
PAWS := $(ROOT)/build/paws/Paws.mesh
FRONT_PAINT := $(ROOT)/build/paws/FrontPaint.npy
PAWS_COAT := $(ROOT)/build/paws/PawsCoat.png
PAWS_INPUTS := $(addprefix $(ROOT)/Art/,Noel-Paws.blend Noel-Cozy.blend) $(FRONT_PAINT) \
	$(addprefix $(ROOT)/Tools/,PawsRuntime.py Plush.py FrontFit.py PawsShape.py PawsTail.py PawsMotion.py \
		CozyBuild.py CozyFace.py CozyMotion.py SkinAudit.py SkinGeometry.py RefinedShape.py)
KIT := $(ROOT)/Art/AssetKit/Noel-Ornaments.blend
PAINTED := $(ROOT)/build/painted

.PHONY: app run art check model turn-proof motion-check paws-check daily-desktop board shaders clean \
	logic-check layout-check part-id-check prebuilt-shaders
# Build the shader library first so a missing/broken Metal toolchain fails
# before Swift compilation or asset painting starts.
app: $(MODEL_LIB) $(CONTENTS)/_CodeSignature/CodeResources
shaders: $(MODEL_LIB)

STUDY := $(ROOT)/build/skeleton
.PHONY: skeleton-runtime skeleton-scene skeleton-check skeleton
skeleton-runtime:
	mkdir -p "$(STUDY)"
	"$(BLENDER)" -b --factory-startup --disable-autoexec "$(ROOT)/Art/Noel.blend" --python-exit-code 1 -P "$(ROOT)/Tools/StudyStage.py"
	xcrun swiftc -swift-version 6 -O -target $$(uname -m)-apple-macosx14.0 $(SWIFT) -o "$(STUDY)/Xmas"
	cp "$(ROOT)/Sources/FelineStudy.metal" "$(STUDY)/"
	"$(STUDY)/Xmas" --skeleton-proof "$(STUDY)"

skeleton-scene: skeleton-runtime
	"$(BLENDER)" -b --factory-startup --disable-autoexec --python-exit-code 1 -P "$(ROOT)/Tools/SkeletonScene.py"

skeleton-check: skeleton-scene
	"$(BLENDER)" -b --factory-startup --disable-autoexec "$(STUDY)/Skeleton.blend" --python-exit-code 1 -P "$(ROOT)/Tools/SkeletonAudit.py"
	"$(BLENDER)" -b --factory-startup --disable-autoexec "$(ROOT)/Art/Noel.blend" --python-exit-code 1 -P "$(ROOT)/Tools/StageProof.py"
	$(PY) "$(ROOT)/Tools/StudyClearance.py"

skeleton: skeleton-check
	$(PY) "$(ROOT)/Tools/SkeletonPreview.py"

# macOS make 3.81 groups multiple outputs from one pattern recipe.
$(ROOT)/build/%/Noel.mesh $(ROOT)/build/%/Painted.png: $(ROOT)/Art/Noel.mesh $(KIT) $(ROOT)/Tools/painted.py
	mkdir -p "$(PAINTED)"
	TMPDIR="$(ROOT)/build" "$(BLENDER)" -b --factory-startup --disable-autoexec "$(KIT)" --python-exit-code 1 -P "$(ROOT)/Tools/painted.py"

# Xcode 26+ ships `metal`/`metallib` in a separately downloadable Metal
# Toolchain component: `xcodebuild -downloadComponent MetalToolchain`. Pass
# METAL=/path/to/metal METALLIB=/path/to/metallib to use another toolchain.
$(MODEL_LIB): $(SHADER_DEPS) $(ROOT)/Makefile
	@mkdir -p "$(ROOT)/build" "$(METAL_CACHE)"
	@if $(METAL) --version >/dev/null 2>&1; then \
		$(METAL) -c "$(ROOT)/Sources/Model.metal" -I "$(ROOT)/Sources" -I "$(ROOT)/Art" \
			-fmodules-cache-path="$(METAL_CACHE)" -mmacosx-version-min=14.0 -o "$(ROOT)/build/Model.air" && \
		$(METALLIB) "$(ROOT)/build/Model.air" -o "$@"; \
	elif [ -f "$(PREBUILT_MODEL_LIB)" ] && [ -f "$(PREBUILT_MODEL_LIB).sources.sha256" ] && \
		[ "$$(cat $(SHADER_DEPS) | shasum -a 256 | awk '{print $$1}')" = "$$(cat "$(PREBUILT_MODEL_LIB).sources.sha256")" ]; then \
		cp "$(PREBUILT_MODEL_LIB)" "$@"; \
		echo "note: Metal Toolchain unavailable; using prebuilt Art/Model.metallib (shader sources match)" >&2; \
	else \
		echo "error: Metal compiler unavailable; install the Metal Toolchain:" >&2; \
		echo "  xcodebuild -downloadComponent MetalToolchain" >&2; \
		echo "  or override METAL=/path/to/metal METALLIB=/path/to/metallib" >&2; \
		exit 1; \
	fi

$(FRONT_PAINT): $(ROOT)/Art/Front.jpg $(ROOT)/Tools/FrontPaint.py $(ROOT)/Tools/FrontFit.py $(ROOT)/Tools/requirements.txt
	$(PY) "$(ROOT)/Tools/FrontPaint.py" "$(ROOT)/Art/Front.jpg" "$@"

$(PAWS_COAT): $(ROOT)/Art/Front.jpg $(ROOT)/Tools/FrontPaint.py $(ROOT)/Tools/FrontFit.py $(ROOT)/Tools/requirements.txt
	$(PY) "$(ROOT)/Tools/FrontPaint.py" "$(ROOT)/Art/Front.jpg" "$@"

$(PAWS): $(PAWS_INPUTS)
	"$(BLENDER)" -b --factory-startup --disable-autoexec "$(ROOT)/Art/Noel-Paws.blend" --python-exit-code 1 -P "$(ROOT)/Tools/PawsRuntime.py"

paws-check: $(PAWS)
	"$(BLENDER)" -b --factory-startup --disable-autoexec "$(ROOT)/Art/Noel-Paws.blend" --python-exit-code 1 -P "$(ROOT)/Tools/PawsMeshCheck.py"

$(CONTENTS)/_CodeSignature/CodeResources: $(SWIFT) $(ASSETS) $(MODEL_LIB) $(PAWS) $(PAWS_COAT) $(ROOT)/Tools/RhythmLicense.txt $(PAINTED)/Noel.mesh $(PAINTED)/Painted.png $(ROOT)/Info.plist $(ROOT)/Makefile
	mkdir -p "$(CONTENTS)/MacOS" "$(CONTENTS)/Resources"
	xcrun swiftc -swift-version 6 -O -target $$(uname -m)-apple-macosx14.0 $(SWIFT) -o "$(CONTENTS)/MacOS/Xmas"
	cp "$(ROOT)/Info.plist" "$(CONTENTS)/Info.plist"
	rm -f "$(CONTENTS)/Resources"/*.metal
	cp $(filter-out %.mesh,$(ASSETS)) "$(MODEL_LIB)" "$(PAWS)" "$(PAWS_COAT)" "$(ROOT)/Tools/RhythmLicense.txt" "$(PAINTED)/Noel.mesh" "$(PAINTED)/Painted.png" "$(CONTENTS)/Resources/"
	codesign -f -s - "$(APP)"

run: app
	open "$(APP)"

model:
	"$(BLENDER)" -b --factory-startup --python-exit-code 1 -P "$(ROOT)/Tools/sculpt.py"

CAT_CONTACTS_LIB := $(ROOT)/build/CatContacts.metallib
PREBUILT_CONTACTS_LIB := $(ROOT)/Art/CatContacts.metallib
$(CAT_CONTACTS_LIB): $(CONTACT_DEPS) $(ROOT)/Makefile
	@mkdir -p "$(ROOT)/build" "$(METAL_CACHE)"
	@if $(METAL) --version >/dev/null 2>&1; then \
		$(METAL) -c "$(ROOT)/Tools/CatContacts.metal" -I "$(ROOT)/Sources" -I "$(ROOT)/Art" \
			-fmodules-cache-path="$(METAL_CACHE)" -mmacosx-version-min=14.0 -o "$(ROOT)/build/CatContacts.air" && \
		$(METALLIB) "$(ROOT)/build/CatContacts.air" -o "$@"; \
	elif [ -f "$(PREBUILT_CONTACTS_LIB)" ] && [ -f "$(PREBUILT_CONTACTS_LIB).sources.sha256" ] && \
		[ "$$(cat $(CONTACT_DEPS) | shasum -a 256 | awk '{print $$1}')" = "$$(cat "$(PREBUILT_CONTACTS_LIB).sources.sha256")" ]; then \
		cp "$(PREBUILT_CONTACTS_LIB)" "$@"; \
		echo "note: Metal Toolchain unavailable; using prebuilt Art/CatContacts.metallib (shader sources match)" >&2; \
	else \
		echo "error: Metal compiler unavailable; install the Metal Toolchain:" >&2; \
		echo "  xcodebuild -downloadComponent MetalToolchain" >&2; \
		echo "  or override METAL=/path/to/metal METALLIB=/path/to/metallib" >&2; \
		exit 1; \
	fi

turn-proof: app $(CAT_CONTACTS_LIB)
	mkdir -p "$(ROOT)/build"
	xcrun swiftc -swift-version 6 -O $(RENDER) "$(ROOT)/Tools/TurnProof.swift" "$(ROOT)/Tools/CatContactCheck.swift" -o "$(ROOT)/build/TurnProof"
	"$(ROOT)/build/TurnProof"

art:
	$(PY) "$(ROOT)/Tools/matte.py"
	iconutil -c icns "$(ROOT)/build/Xmas.iconset" -o "$(ROOT)/Art/Xmas.icns"
	"$(BLENDER)" -b --factory-startup --python-exit-code 1 -P "$(ROOT)/Tools/scene.py"
	$(PY) "$(ROOT)/Tools/music.py"

layout-check:
	python3 "$(ROOT)/Tools/PoseLayoutCheck.py"

part-id-check:
	python3 "$(ROOT)/Tools/PartIDCheck.py"

motion-check:
	mkdir -p "$(ROOT)/build"
	@set -e; for pair in CatMotion:CatMotion OrnamentMotion:Ornament DragMotion:Drag DailyGift:Daily; do \
		name=$${pair%:*}; test=$${pair#*:}Check; \
		extra=""; case "$$name" in CatMotion) extra="$(ROOT)/Sources/CatRig.swift";; DailyGift) extra="$(ROOT)/Sources/DailyStore.swift";; esac; \
		xcrun swiftc -swift-version 6 -O "$(ROOT)/Sources/GiftCatalog.swift" "$(ROOT)/Sources/PartIDs.swift" "$(ROOT)/Sources/BranchSites.swift" "$(ROOT)/Sources/$$name.swift" $${extra:+"$$extra"} "$(ROOT)/Tools/$$test.swift" -o "$(ROOT)/build/$$test"; \
		"$(ROOT)/build/$$test"; \
	done

logic-check: motion-check layout-check part-id-check

check: logic-check turn-proof
	codesign --verify --strict "$(APP)"
	mkdir -p "$(ROOT)/build"
	"$(CONTENTS)/MacOS/Xmas" --proof "$(ROOT)/build"
	$(PY) "$(ROOT)/Tools/verify.py"

# This executable alone gets an injected three-day clock and throwaway ledger.
DAILY_APP := $(ROOT)/build/DailyDesktop.app/Contents
daily-desktop: app
	mkdir -p "$(DAILY_APP)/MacOS" "$(ROOT)/build/DayFrames"
	@test -L "$(DAILY_APP)/Resources" || ln -s "$(CONTENTS)/Resources" "$(DAILY_APP)/Resources"
	xcrun swiftc -swift-version 6 -target $$(uname -m)-apple-macosx14.0 $(filter-out $(ROOT)/Sources/main.swift,$(SWIFT)) "$(ROOT)/Tools/DailyDesktop.swift" -o "$(DAILY_APP)/MacOS/DailyDesktop"
	@set -e; for mode in "$(FILM)" "--reduce"; do \
		id=$$(uuidgen); \
		"$(DAILY_APP)/MacOS/DailyDesktop" "$$id" "$$mode"; \
		"$(DAILY_APP)/MacOS/DailyDesktop" "$$id" "$$mode" --restart; \
	done
	cmp "$(ROOT)/build/DayFrames/reduced.png" "$(ROOT)/build/DayFrames/still.png"

board: turn-proof
	$(PY) "$(ROOT)/Tools/board.py"

# Only build outputs live under $(ROOT)/build; keep everything else.
clean:
	rm -rf "$(ROOT)/build"

# Refresh the checked-in libraries used when the Metal Toolchain component is
# unavailable. This requires a working compiler; normal builds use it when present.
prebuilt-shaders:
	@$(METAL) --version >/dev/null 2>&1 || { \
		echo "error: a working Metal Toolchain is required to refresh prebuilt shaders" >&2; \
		exit 1; }
	$(MAKE) -B "$(MODEL_LIB)" "$(CAT_CONTACTS_LIB)" METAL="$(METAL)" METALLIB="$(METALLIB)"
	cp "$(MODEL_LIB)" "$(PREBUILT_MODEL_LIB)"
	cp "$(CAT_CONTACTS_LIB)" "$(PREBUILT_CONTACTS_LIB)"
	cat $(SHADER_DEPS) | shasum -a 256 | awk '{print $$1}' > "$(PREBUILT_MODEL_LIB).sources.sha256"
	cat $(CONTACT_DEPS) | shasum -a 256 | awk '{print $$1}' > "$(PREBUILT_CONTACTS_LIB).sources.sha256"

CLOCKWORK_APP := $(ROOT)/build/ClockworkCheck.app/Contents
.PHONY: clockwork-check
clockwork-check: app
	mkdir -p "$(CLOCKWORK_APP)/MacOS"
	@test -L "$(CLOCKWORK_APP)/Resources" || ln -s "$(CONTENTS)/Resources" "$(CLOCKWORK_APP)/Resources"
	xcrun swiftc -swift-version 6 -target $$(uname -m)-apple-macosx14.0 $(RENDER) "$(ROOT)/Sources/TreeView.swift" "$(ROOT)/Sources/Turntable.swift" "$(ROOT)/Tools/ClockworkCheck.swift" -o "$(CLOCKWORK_APP)/MacOS/ClockworkCheck"
	"$(CLOCKWORK_APP)/MacOS/ClockworkCheck"

.PHONY: ambient-check
ambient-check: app
	xcrun swiftc -swift-version 6 -O "$(ROOT)/Sources/AmbientEffects.swift" "$(ROOT)/Tools/AmbientCheck.swift" -o "$(ROOT)/build/AmbientCheck"
	"$(ROOT)/build/AmbientCheck"
	xcrun swiftc -swift-version 6 -O "$(ROOT)/Sources/SnowSites.swift" "$(ROOT)/Tools/SnowCheck.swift" -o "$(ROOT)/build/SnowCheck"
	"$(ROOT)/build/SnowCheck"
	xcrun swiftc -swift-version 6 -O $(RENDER) "$(ROOT)/Tools/AmbientProof.swift" -o "$(ROOT)/build/AmbientProof"
	"$(ROOT)/build/AmbientProof"

EFFECTS_APP := $(ROOT)/build/EffectsDesktop.app/Contents
.PHONY: effects-desktop
effects-desktop: app
	mkdir -p "$(EFFECTS_APP)/MacOS"
	@test -L "$(EFFECTS_APP)/Resources" || ln -s "$(CONTENTS)/Resources" "$(EFFECTS_APP)/Resources"
	xcrun swiftc -swift-version 6 -target $$(uname -m)-apple-macosx14.0 $(filter-out $(ROOT)/Sources/main.swift,$(SWIFT)) "$(ROOT)/Tools/EffectsDesktop.swift" -o "$(EFFECTS_APP)/MacOS/EffectsDesktop"
	"$(EFFECTS_APP)/MacOS/EffectsDesktop"
