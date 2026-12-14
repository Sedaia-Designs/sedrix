from build_logic import Greeting, SampleError

from sedaia_build import Project, lazy, resolve

project = Project(__file__)

with project.configure(Greeting) as greeting:
    greeting.name = lazy(lambda: "sample extension")


@project.task(description="Say hello")
def hello() -> None:
    print(f"hello, {resolve(project.config(Greeting).name)}")


@project.task(depends_on=["hello"], description="Build the sample extension")
def build() -> None:
    print("built")


@project.task(description="Always fails")
def broken() -> None:
    raise SampleError("the sample task failed on purpose")


@project.task(name="no-description")
def undocumented() -> None:
    pass
