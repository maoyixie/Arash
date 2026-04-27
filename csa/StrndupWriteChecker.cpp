#include "clang/AST/Expr.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/ProgramStateTrait.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/MemRegion.h"

using namespace clang;
using namespace clang::ento;

extern "C" const char clang_analyzerAPIVersionString[];

REGISTER_SET_WITH_PROGRAMSTATE(StrndupRegions, const MemRegion *)

static const MemRegion *toBase(const MemRegion *R)
{
    return R ? R->getBaseRegion() : nullptr;
}

class StrndupWriteChecker
    : public Checker<check::PostCall, check::Location>
{

    mutable std::unique_ptr<BugType> BT;

public:
    void checkPostCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!Call.isGlobalCFunction("strndup"))
            return;

        if (const MemRegion *R = toBase(Call.getReturnValue().getAsRegion()))
        {
            ProgramStateRef St = C.getState()->add<StrndupRegions>(R);
            C.addTransition(St);
        }
    }

    void checkLocation(SVal Loc, bool IsLoad,
                       const Stmt *S, CheckerContext &C) const
    {
        if (IsLoad)
            return;

        const MemRegion *R = toBase(Loc.getAsRegion());
        if (!R)
            return;

        ProgramStateRef St = C.getState();
        if (!St->contains<StrndupRegions>(R))
            return;

        if (!BT)
            BT = std::make_unique<BugType>(
                this, "write past strndup buffer", "Buffer Error");

        ExplodedNode *N = C.generateNonFatalErrorNode();
        if (!N)
            return;

        auto Rpt = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "Buffer returned by strndup() may be shorter than the requested "
            "length; writing into it without validating its actual size can overflow.",
            N);
        if (const auto *E = dyn_cast_or_null<Expr>(S))
            Rpt->addRange(E->getSourceRange());
        C.emitReport(std::move(Rpt));

        St = St->remove<StrndupRegions>(R);
        C.addTransition(St);
    }
};

extern "C" void registerStrndupWriteChecker(CheckerRegistry &registry)
{
    registry.addChecker<StrndupWriteChecker>(
        "fuzzer.StrndupWrite",
        "Detect unchecked writes into buffer returned by strndup()",
        "");
}
