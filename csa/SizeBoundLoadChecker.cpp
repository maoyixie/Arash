#include <optional>
#include "clang/AST/Type.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/DynamicExtent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/ProgramState.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

namespace
{
    class SizeBoundLoadChecker : public Checker<check::Location>
    {
        mutable std::unique_ptr<BugType> BT;

    public:
        void checkLocation(SVal Loc, bool isLoad,
                           const Stmt *S, CheckerContext &C) const;

    private:
        void report(const MemRegion *R, const Expr *LoadE,
                    uint64_t Needed, uint64_t Available,
                    CheckerContext &C) const;
    };

    void SizeBoundLoadChecker::checkLocation(SVal Loc, bool isLoad,
                                             const Stmt *S,
                                             CheckerContext &C) const
    {
        if (!isLoad)
            return;

        auto LV = Loc.getAs<loc::MemRegionVal>();
        if (!LV)
            return;

        const MemRegion *Base = LV->getRegion()->getBaseRegion();
        if (!Base || isa<CodeTextRegion>(Base))
            return;

        ProgramStateRef St = C.getState();
        SValBuilder &SVB = C.getSValBuilder();

        DefinedOrUnknownSVal ExtV = getDynamicExtent(St, Base, SVB);
        auto ExtCI = ExtV.getAs<nonloc::ConcreteInt>();
        if (!ExtCI)
            return;

        uint64_t Available = ExtCI->getValue().getLimitedValue();

        RegionOffset RO = LV->getRegion()->getAsOffset();
        if (!RO.isValid() || RO.hasSymbolicOffset())
            return;

        uint64_t ByteOffset = RO.getOffset();

        QualType T;
        if (const auto *LE = dyn_cast_or_null<Expr>(S))
            T = LE->getType();
        if (T.isNull())
            return;

        uint64_t Needed = C.getASTContext().getTypeSizeInChars(T).getQuantity();
        if (Needed == 0)
            return;

        if (ByteOffset + Needed <= Available)
            return;

        report(Base, dyn_cast_or_null<Expr>(S), Needed, Available, C);
    }

    void SizeBoundLoadChecker::report(const MemRegion *R, const Expr *LoadE,
                                      uint64_t Needed, uint64_t Available,
                                      CheckerContext &C) const
    {
        if (!BT)
            BT = std::make_unique<BugType>(
                this, "Load exceeds remaining object size", "Buffer Error");

        SmallString<128> Msg;
        llvm::raw_svector_ostream OS(Msg);
        OS << "Load of " << Needed << " byte"
           << (Needed > 1 ? "s" : "")
           << " exceeds remaining " << Available << " byte"
           << (Available != 1 ? "s" : "") << " in object";

        ExplodedNode *N = C.generateNonFatalErrorNode();
        if (!N)
            return;

        auto Report = std::make_unique<PathSensitiveBugReport>(*BT, OS.str(), N);
        if (LoadE)
            Report->addRange(LoadE->getSourceRange());
        C.emitReport(std::move(Report));
    }
}

extern "C" void registerSizeBoundLoadChecker(CheckerRegistry &registry)
{
    registry.addChecker<SizeBoundLoadChecker>(
        "fuzzer.SizeBoundLoad",
        "Detect loads that overrun the remaining bytes of the pointed‑to buffer",
        "");
}
