const dropArea = document.getElementById("drop-area");
const fileInput = document.getElementById("fileElem");

if(dropArea){
    dropArea.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropArea.classList.add("dragging");
    });

    dropArea.addEventListener("dragleave", () => {
        dropArea.classList.remove("dragging");
    });

    dropArea.addEventListener("drop", (e) => {
        e.preventDefault();
        dropArea.classList.remove("dragging");

        fileInput.files = e.dataTransfer.files;
    });
}