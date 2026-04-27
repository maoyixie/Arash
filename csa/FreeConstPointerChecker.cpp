#include <optional>
#include "clang/AST/Expr.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

extern "C" const char clang_analyzerAPIVersionString[];

static bool pointsToReadOnlyString(SVal V, ProgramStateRef St)
{
    const MemRegion *R = nullptr;
    if (auto L = V.getAs<loc::MemRegionVal>())
        R = L->getRegion();
    else if (auto RVal = V.getAs<nonloc::LocAsInteger>())
        if (auto L2 = RVal->getLoc().getAs<loc::MemRegionVal>())
            R = L2->getRegion();

    if (!R)
        return false;

    if (isa<GlobalsSpaceRegion>(R->getMemorySpace()))
    {
        const auto *GR = cast<GlobalsSpaceRegion>(R->getMemorySpace());
        return GR->getKind() ==
               GlobalsSpaceRegion::GlobalImmutableSpaceRegionKind;
    }
    return false;
}

class FreeConstPointerChecker : public Checker<check::PreCall>
{
    mutable std::unique_ptr<BugType> BT;

public:
    void checkPreCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!Call.isGlobalCFunction("free"))
            return;

        ProgramStateRef St = C.getState();
        SVal PtrV = Call.getArgSVal(0);

        if (!pointsToReadOnlyString(PtrV, St))
            return;

        if (!BT)
            BT = std::make_unique<BugType>(
                this, "free on non-heap memory", "Memory Error");

        ExplodedNode *N = C.generateNonFatalErrorNode();
        if (!N)
            return;

        auto R = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "Argument to free() points to a string literal or other "
            "read-only global memory; calling free() on it causes a crash.",
            N);
        R->addRange(Call.getArgExpr(0)->getSourceRange());
        C.emitReport(std::move(R));
    }
};

extern "C" void registerFreeConstPtrChecker(CheckerRegistry &registry)
{
    registry.addChecker<FreeConstPointerChecker>(
        "fuzzer.FreeConstPointer",
        "Detect free() called on string literal / global const memory", "");
}
